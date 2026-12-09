"""Compare a prespecified residual sign-stability rule on the locked Manchester replay."""

import argparse
import hashlib
import json
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

import numpy as np
from adaptation import ROLLING_LOOKBACK
from evaluate import _selected, patient_tracks
from readiness_study import PROFILE_SHA256, locked_profile, paired_summary
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import add_analogue_features
from t1d_forecasting.offline_inference import forecast_payload
from t1d_forecasting.windows import make_windows
from uom import ARCHIVE_SHA256, read_official_uom


def stability(history, cutoff, update):
    """Two adjacent seven-day blocks must independently support the signed update."""
    masks = []
    for end in (cutoff - ROLLING_LOOKBACK / 2, cutoff):
        errors = [
            error
            for known, observed, error in history
            if end - ROLLING_LOOKBACK / 2 < observed <= end and known <= cutoff
        ]
        if len(errors) < 24:
            return np.zeros(4, dtype=bool), "sparse"
        masks.append(np.sign(np.median(errors, axis=0)) == np.sign(update))
    return masks[0] & masks[1], "supported"


def score(rows, population, candidate, radii):
    target = np.array([r.targets for r in rows])
    error = candidate - target
    intervals = np.broadcast_to(radii, candidate.shape)
    issued = np.array(
        [
            forecast_payload(p[None], r[None])["status"] == "eligible_offline_research"
            for p, r in zip(candidate, intervals, strict=True)
        ]
    )
    people = np.array([r.scope for r in rows])
    masks = [people == person for person in sorted(set(people))]
    paired = [
        (abs(population[m] - target[m]).mean(axis=0), abs(error[m]).mean(axis=0)) for m in masks
    ]
    incidence = {}
    for key, actual, signal in (
        ("low", target < 70, candidate < 70),
        ("high", target > 180, candidate > 180),
    ):
        selected = actual & issued[:, None]
        count = selected.sum(axis=0)

        def rate(n, d):
            return [float(a / b) if b else None for a, b in zip(n, d, strict=True)]

        participant_sensitivity = []
        for j in range(4):
            values = [
                signal[m & selected[:, j], j].mean() for m in masks if (m & selected[:, j]).any()
            ]
            participant_sensitivity.append(
                {
                    "participants": len(values),
                    "min_median_max": np.quantile(values, [0, 0.5, 1]).tolist() if values else None,
                }
            )
        incidence[key] = {
            "observed": actual.sum(axis=0).tolist(),
            "issued_observed": count.tolist(),
            "withheld_observed": actual[~issued].sum(axis=0).tolist(),
            "true_positive": (selected & signal).sum(axis=0).tolist(),
            "false_positive": (signal & ~actual & issued[:, None]).sum(axis=0).tolist(),
            "false_negative": (selected & ~signal).sum(axis=0).tolist(),
            "issued_bias_mg_dl": rate(np.where(selected, error, 0.0).sum(axis=0), count),
            "issued_interval_coverage": rate(
                (selected & (abs(error) <= intervals)).sum(axis=0), count
            ),
            "participant_sensitivity_distribution": participant_sensitivity,
        }
    diff = np.stack([b - a for a, b in paired])
    return paired_summary(paired) | {
        "windows": len(rows),
        "issued": int(issued.sum()),
        "withheld": int((~issued).sum()),
        "participants_deteriorated": (diff > 0).sum(axis=0).tolist(),
        "macro_bias_mg_dl": np.mean([error[m].mean(axis=0) for m in masks], axis=0).tolist(),
        "all_window_macro_coverage": np.mean(
            [(abs(error[m]) <= intervals[m]).mean(axis=0) for m in masks], axis=0
        ).tolist(),
        "outcome_strata": incidence,
    }


def run(args):
    profile = locked_profile(args.profile)
    sources, _ = read_official_uom(args.source)
    initial, counts = make_windows(sources, include_history=True, allow_event_time_replay=True)
    rows = add_analogue_features(initial)
    x = np.asarray([row.features for row in rows], dtype=np.float32)
    last = np.asarray([[row.features[11] * 100] for row in rows])
    pop, manifest, hashes = predict_frozen(x, last, args.history, args.analogues)
    profile.verify_models(hashes, manifest["selected_by_horizon"])
    warm, cold = patient_tracks(rows, pop, personal_intervals=True)
    locked = _selected(warm, profile.point_profiles)
    base = warm.points("frozen-v5")
    radii = profile.intervals().radii(warm.recent_error)
    # Candidate hypothesis frozen before execution. Use only mature, eligible outcomes.
    histories = defaultdict(list)
    for row, point in zip(rows, pop, strict=True):
        if row.partition != "testing" and row.label_available_at is not None:
            histories[row.scope].append(
                (
                    max(row.label_available_at, row.label_end),
                    row.label_end,
                    np.asarray(row.targets) - point,
                )
            )

    times = {}
    for person, history in histories.items():
        history.sort(key=lambda item: item[1])
        times[person] = [observed for _, observed, _ in history]
    alternative = base.copy()
    groups = []
    for i, row in enumerate(warm.rows):
        person = row.scope
        left = bisect_right(times[person], row.cutoff - ROLLING_LOOKBACK)
        right = bisect_right(times[person], row.cutoff)
        update = locked[i] - base[i]
        mask, group = stability(histories[person][left:right], row.cutoff, update)
        alternative[i] += np.where(mask, update, 0)
        groups.append(group)
    studies = {}
    for name, p in {"population": base, "locked": locked, "sign_stable_v1": alternative}.items():
        studies[name] = score(
            warm.rows, base, p, manifest["calibration_radii"] if name == "population" else radii
        )
    # Persistence borrows frozen reference widths only for this comparison.
    persistence = np.repeat([[row.features[11] * 100] for row in warm.rows], 4, axis=1)
    studies["persistence_reference"] = score(
        warm.rows, base, persistence, manifest["calibration_radii"]
    )
    group_scores = {}
    for group in sorted(set(groups)):
        mask = np.array(groups) == group
        subset = [r for r, keep in zip(warm.rows, mask, strict=True) if keep]
        group_scores[group] = score(subset, base[mask], alternative[mask], radii[mask])
    return {
        "protocol": "phase07-residual-sign-stability-v1",
        "source_sha256": ARCHIVE_SHA256,
        "evaluation_code_sha256": hashlib.sha256(
            Path(__file__).read_text(encoding="utf-8").encode()
        ).hexdigest(),
        "candidate_profile_sha256": PROFILE_SHA256,
        "model_digests": hashes,
        "selected_point_profiles": profile.point_profiles,
        "horizon_minutes": [30, 60, 90, 120],
        "cohort": "T1D-UOM v1.0.4, previously studied, 5-minute eligible windows",
        "partition": "within-person chronological replay, seven-day warm-up, event time",
        "window_pipeline_counts": counts,
        "cold": score(
            cold.rows,
            cold.points("frozen-v5"),
            cold.points("frozen-v5"),
            manifest["calibration_radii"],
        ),
        "warm": studies,
        "candidate_by_history": group_scores,
        "outcome_identity": "retrospective complete four-horizon archive measurements",
        "missing_outcomes": "complete windows only, prospective ascertainment unknown",
        "independent_clinical_validation": False,
        "eligible_for_activation": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "profile", "history", "analogues", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    result = run(args)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")
