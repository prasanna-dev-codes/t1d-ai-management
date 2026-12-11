"""Replay the Phase 07 offline output gate on the pinned Manchester archive."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from evaluate import _selected, patient_tracks
from readiness_study import PROFILE_SHA256, locked_profile
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import add_analogue_features
from t1d_forecasting.offline_inference import forecast_payload
from t1d_forecasting.windows import Window, make_windows
from uom import ARCHIVE_SHA256, read_official_uom


def audit(rows: list[Window], points: Any, radii: Any) -> dict[str, Any]:
    """The release decision sees only predictions. Score observed outcomes after release."""
    if not rows or points.shape != (len(rows), 4):
        raise ValueError("Expected four predictions for each forecast window")
    if np.shape(radii) not in ((4,), (1, 4), points.shape):
        raise ValueError("Expected four interval radii per window or four shared radii")
    widths = np.broadcast_to(radii, points.shape)
    issued_by_person: Counter[str] = Counter()
    covered: dict[str, Any] = {}
    withheld: Counter[str] = Counter()
    issued_mask = np.zeros(len(rows), dtype=bool)
    for i, row in enumerate(rows):
        payload = forecast_payload(points[i : i + 1], widths[i : i + 1])
        if payload["status"] == "abstained":
            if payload["points"] or len(payload["reason_codes"]) != 1:
                raise ValueError("Unexpected abstention payload")
            withheld[payload["reason_codes"][0]] += 1
            continue
        if payload["status"] != "eligible_offline_research" or tuple(
            p["horizon_minutes"] for p in payload["points"]
        ) != (30, 60, 90, 120):
            raise ValueError("Unexpected issued forecast")
        hits = np.asarray(
            [
                p["lower_mg_dl"] <= target <= p["upper_mg_dl"]
                for target, p in zip(row.targets, payload["points"], strict=True)
            ]
        )
        issued_by_person[row.scope] += 1
        issued_mask[i] = True
        if row.scope not in covered:
            covered[row.scope] = np.zeros(4, dtype=int)
        covered[row.scope] += hits
    # Outcome strata are calculated after release and never enter the forecast decision.
    targets = np.asarray([row.targets for row in rows], dtype=float)
    if targets.shape != points.shape or not np.isfinite(targets).all() or (targets <= 0).any():
        raise ValueError("Expected four positive observed outcomes per window")
    strata = {}
    for name, observed, predicted in (
        ("below_70", targets < 70, points < 70),
        ("above_180", targets > 180, points > 180),
    ):
        strata[name] = {
            "observed": observed.sum(axis=0).tolist(),
            "withheld_observed": observed[~issued_mask].sum(axis=0).tolist(),
            "issued_true_positive": (observed & predicted)[issued_mask].sum(axis=0).tolist(),
            "issued_false_positive": (~observed & predicted)[issued_mask].sum(axis=0).tolist(),
            "issued_false_negative": (observed & ~predicted)[issued_mask].sum(axis=0).tolist(),
        }
    return {
        "retrospective_point_range_counts": strata,
        "eligible_input_windows": len(rows),
        "issued": issued_by_person.total(),
        "withheld": withheld.total(),
        "withheld_by_reason": dict(withheld),
        "participants_with_input": len({row.scope for row in rows}),
        "participants_with_issued_forecasts": len(issued_by_person),
        "issued_participant_mean_coverage": np.mean(
            [count / issued_by_person[person] for person, count in covered.items()], axis=0
        ).tolist()
        if covered
        else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "history", "analogues", "profile", "output"):
        parser.add_argument(f"--{key}", required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Write aggregate reports outside the repository")
    artifact = locked_profile(args.profile)
    sources, _ = read_official_uom(args.source)
    rows, _ = make_windows(sources, include_history=True, allow_event_time_replay=True)
    rows = add_analogue_features(rows)
    features = np.asarray([row.features for row in rows], dtype=np.float32)
    last = np.asarray([[row.features[11] * 100] for row in rows])
    baseline, manifest, hashes = predict_frozen(features, last, args.history, args.analogues)
    artifact.verify_models(hashes, manifest["selected_by_horizon"])
    warm, cold = patient_tracks(rows, baseline, personal_intervals=True)
    result = {
        "protocol": "phase08-uom-offline-release-audit-v2",
        "availability": "retrospective-event-time-replay",
        "source_sha256": ARCHIVE_SHA256,
        "profile_sha256": PROFILE_SHA256,
        "horizons_minutes": [30, 60, 90, 120],
        "cold": audit(cold.rows, cold.points("frozen-v5"), manifest["calibration_radii"]),
        "warm": audit(
            warm.rows,
            _selected(warm, artifact.point_profiles),
            artifact.intervals().radii(warm.recent_error),
        ),
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    main()
