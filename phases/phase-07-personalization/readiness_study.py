"""Compare fixed observation periods on identical later T1D-UOM forecast windows."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from adaptation import initial_correction
from artifact import InferenceArtifact
from evaluate import _selected, patient_tracks
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import add_analogue_features
from t1d_forecasting.datasets import OfflineEvent, SourceData
from t1d_forecasting.windows import Window, make_windows
from uom import ARCHIVE_SHA256, read_official_uom

PERIODS = (3, 7, 14)
SLOT = timedelta(minutes=5)
PROFILE_SHA256 = "7be5941ba20bb02ff671493b738d44d1ab031e37535fbc32c4dec61b6b46c2c2"


def locked_profile(path: Path) -> InferenceArtifact:
    artifact, digest = InferenceArtifact.read(path)
    if digest != PROFILE_SHA256:
        raise ValueError("Observation study requires the original pooled Phase 07 profile")
    return artifact


def observation(events: list[OfflineEvent], start: datetime, days: int) -> dict[str, int]:
    """Count occupied five-minute slots and missing runs, including both edges."""
    end = start + timedelta(days=days)
    size = (end - start) // SLOT
    slots: set[int] = set()
    context: Counter[str] = Counter()
    for event in events:
        if (
            not start <= event.time < end
            or (event.available_at is not None and event.available_at > end)
            or event.value is None
            or event.observation_status != "recorded"
        ):
            continue
        if event.kind == "glucose":
            slots.add((event.time - start) // SLOT)
        elif event.kind in {"bolus", "carbohydrate"}:
            context[event.kind] += 1
    boundaries = [-1, *sorted(slots), size]
    return {
        "possible_slots": size,
        "observed_slots": len(slots),
        "largest_empty_run_minutes": 5 * max(b - a - 1 for a, b in pairwise(boundaries)),
        "recorded_carbs": context["carbohydrate"],
        "recorded_bolus": context["bolus"],
    }


def fixed_predictions(
    rows: list[Window], points: Any, start: datetime, days: int, scoring: list[int]
) -> tuple[Any, int]:
    if days not in PERIODS:
        raise ValueError("Unsupported observation period")
    end = start + timedelta(days=days)
    if len({row.scope for row in rows}) > 1 or any(
        rows[i].cutoff < start + timedelta(days=max(PERIODS)) for i in scoring
    ):
        raise ValueError("Single participant and common post-observation scoring required")
    eligible = [
        i
        for i, row in enumerate(rows)
        if row.partition != "testing"
        and start <= row.cutoff < end
        and row.label_available_at is not None
        and max(row.label_end, row.label_available_at) <= end
    ]
    targets = np.asarray([row.targets for row in rows]).reshape(-1, 4)
    correction = initial_correction(targets[eligible] - points[eligible])
    adjusted = points[scoring] + correction
    return np.where(adjusted > 0, adjusted, points[scoring]), len(eligible)


def paired_summary(pairs: list[tuple[Any, Any]]) -> dict[str, Any]:
    """Each participant contributes one paired MAE vector, irrespective of window count."""
    if not pairs:
        return {"participants": 0}
    base, candidate = (np.stack(v) for v in zip(*pairs, strict=True))
    diff = candidate - base
    rng = np.random.default_rng(707)
    indices = rng.integers(len(diff), size=(2000, len(diff)))
    return {
        "participants": len(pairs),
        "frozen_mae": base.mean(axis=0).tolist(),
        "candidate_mae": candidate.mean(axis=0).tolist(),
        "candidate_minus_frozen_mae": diff.mean(axis=0).tolist(),
        "paired_bootstrap_95_percentile": np.quantile(
            diff[indices].mean(axis=1), [0.025, 0.975], axis=0
        ).tolist()
        if len(diff) >= 3
        else None,
        "participants_improved": (diff < 0).sum(axis=0).tolist(),
    }


def study(
    sources: tuple[SourceData, ...],
    windows: list[Window],
    baseline: Any,
    artifact: InferenceArtifact,
) -> dict[str, Any]:
    events: dict[str, list[OfflineEvent]] = defaultdict(list)
    positions: dict[str, list[int]] = defaultdict(list)
    for source in sources:
        for event in source.events:
            events[":".join(event.scope)].append(event)
    for i, row in enumerate(windows):
        positions[row.scope].append(i)
    if set(positions) - set(events):
        raise ValueError("Forecast scope missing from source")
    warm, _ = patient_tracks(windows, baseline)
    locked = {
        (row.scope, row.cutoff): p
        for row, p in zip(warm.rows, _selected(warm, artifact.point_profiles), strict=True)
    }
    if len(locked) != len(warm.rows):
        raise ValueError("Ambiguous warm forecast identity")
    quality_by_days: dict[int, list[dict[str, int]]] = defaultdict(list)
    pairs_by_days: dict[int, list[tuple[Any, Any]]] = defaultdict(list)
    locked_pairs = []
    n_scored = 0
    for scope, records in sorted(events.items()):
        glucose = [event.time for event in records if event.kind == "glucose"]
        if not glucose:
            continue
        start = min(glucose)
        indices = positions[scope]
        rows = [windows[i] for i in indices]
        # Match the locked profile's warm track as well as the longest observation period.
        scoring = [
            i
            for i, row in enumerate(rows)
            if row.cutoff >= start + timedelta(days=max(PERIODS)) and (scope, row.cutoff) in locked
        ]
        points = baseline[indices]
        target = np.asarray([rows[i].targets for i in scoring]).reshape(-1, 4)
        if scoring:
            base_error = np.abs(points[scoring] - target).mean(axis=0)
            locked_points = np.asarray([locked[scope, rows[i].cutoff] for i in scoring])
            locked_pairs.append((base_error, np.abs(locked_points - target).mean(axis=0)))
            n_scored += len(scoring)
        for days in PERIODS:
            prediction, count = fixed_predictions(rows, points, start, days, scoring)
            quality_by_days[days].append(
                observation(records, start, days) | {"matured_windows": count}
            )
            if scoring:
                pairs_by_days[days].append((base_error, np.abs(prediction - target).mean(axis=0)))
    if not n_scored:
        raise ValueError("No common post-observation forecasts")
    results = {}
    for days in PERIODS:
        quality = quality_by_days[days]
        results[str(days)] = {
            "source_participants_with_cgm": len(quality),
            "participants_with_matured_windows": sum(q["matured_windows"] > 0 for q in quality),
            "total_matured_windows": sum(q["matured_windows"] for q in quality),
            "participants_with_recorded_carbs": sum(q["recorded_carbs"] > 0 for q in quality),
            "participants_with_recorded_bolus": sum(q["recorded_bolus"] > 0 for q in quality),
            "median_5min_slot_occupancy": float(
                np.median([q["observed_slots"] / q["possible_slots"] for q in quality])
            ),
            "median_longest_empty_run_minutes": float(
                np.median([q["largest_empty_run_minutes"] for q in quality])
            ),
            "common_scored_windows": n_scored,
            "fixed_offset": paired_summary(pairs_by_days[days]),
        }
    return {
        "periods_days": results,
        "locked_rolling_profile_on_common_windows": paired_summary(locked_pairs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "history", "analogues", "profile", "output"):
        parser.add_argument(f"--{key}", required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Write research results outside Git")
    artifact = locked_profile(args.profile)
    sources, _ = read_official_uom(args.source)
    raw, _ = make_windows(sources, include_history=True, allow_event_time_replay=True)
    windows = add_analogue_features(raw)
    features = np.asarray([row.features for row in windows], dtype=np.float32)
    last = np.asarray([[row.features[11] * 100] for row in windows])
    points, manifest, hashes = predict_frozen(features, last, args.history, args.analogues)
    artifact.verify_models(hashes, manifest["selected_by_horizon"])
    report = {
        "protocol": "phase07-uom-readiness-v1",
        "availability": "retrospective-event-time-replay",
        "horizons_minutes": [30, 60, 90, 120],
        "archive_sha256": ARCHIVE_SHA256,
        "profile_sha256": PROFILE_SHA256,
        "frozen_model_sha256": hashes,
        **study(sources, windows, points, artifact),
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, allow_nan=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
