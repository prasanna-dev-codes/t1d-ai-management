"""Compare frozen forecast and uncertainty candidates on predeclared retrospective cohorts."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

CACHE_SHA256 = "744410ad4b16e199b8cfa97129d9cdc65819c7aabdcecf6a148a95437ff9bf28"
NATIVE_SHA256 = "c01ec24a06a0fc761abd05a3d9a3a62998d10fbfacede5ef1ab5d5fae88ae894"
SEED = 42617


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def weights(people):
    _, inverse, counts = np.unique(people, return_inverse=True, return_counts=True)
    return 1.0 / counts[inverse]


def quantile(values, mass, level):
    """Inverse empirical CDF with equal participant mass (including ties)."""
    if not len(values) or not np.isfinite(values).all() or np.any(mass <= 0):
        raise ValueError("Invalid observations or weights")
    order = np.argsort(values, kind="stable")
    frequency = np.cumsum(mass[order])
    return float(values[order[np.searchsorted(frequency, level * frequency[-1])]])


def calibrate(actual, point, volatility, people):
    mass = weights(people)
    cutoff = quantile(volatility, mass, 0.5)
    err = np.abs(actual - point)
    radii = []
    for group in [np.ones(len(people), dtype=bool), volatility <= cutoff, volatility > cutoff]:
        # Reweight patients within each stratum so prolific participants cannot dominate.
        local = weights(people[group])
        radii.append([quantile(column, local, 0.90) for column in err[group].T])
    return cutoff, np.array(radii)


def macro(values, people):
    return np.stack([values[people == p].mean(axis=0) for p in np.unique(people)])


def intervals(point, actual, radii, people, reference):
    width = np.broadcast_to(2 * radii, point.shape)
    low, high = point - radii, point + radii
    covered = macro((actual >= low) & (actual <= high), people)
    score = width + 20 * (np.maximum(low - actual, 0) + np.maximum(actual - high, 0))
    mass = weights(people)
    return {
        "coverage": covered.mean(axis=0).tolist(),
        "participant_coverage_p10_p50_p90": np.quantile(covered, [0.1, 0.5, 0.9], axis=0).tolist(),
        "mean_width": np.average(width, axis=0, weights=mass).tolist(),
        "width_ratio_to_original": (
            np.average(width, axis=0, weights=mass) / (2 * reference)
        ).tolist(),
        "width_p50_p95": [[quantile(col, mass, q) for col in width.T] for q in (0.5, 0.95)],
        "interval_score_90": np.average(score, axis=0, weights=mass).tolist(),
        "would_withhold_nonpositive_lower": int((low <= 0).any(axis=1).sum()),
        "invalid_order_or_nonfinite": int(
            ((low > high) | ~np.isfinite(low + high)).any(axis=1).sum()
        ),
    }


def scores(point, actual, last, people):
    if (
        point.shape != actual.shape
        or point.shape != (len(people), 4)
        or last.shape != (len(people),)
    ):
        raise ValueError("Unaligned forecast inputs")
    if not all(np.isfinite(item).all() for item in (point, actual, last)):
        raise ValueError("Nonfinite values")
    result = {}
    persistence = np.broadcast_to(last[:, None], point.shape)
    original = macro(np.abs(point - actual), people)
    mass = weights(people)
    samples = np.random.default_rng(SEED).integers(len(original), size=(2000, len(original)))
    for name, candidate in [
        ("frozen", point),
        ("persistence", persistence),
        ("half_blend", (point + persistence) / 2),
    ]:
        err = candidate - actual
        by_patient = macro(np.abs(err), people)
        delta = by_patient - original
        result[name] = {
            "mae": by_patient.mean(axis=0).tolist(),
            "rmse": np.sqrt(macro(err**2, people).mean(axis=0)).tolist(),
            "median_abs_error": [quantile(col, mass, 0.5) for col in np.abs(err).T],
            "bias": macro(err, people).mean(axis=0).tolist(),
            "participant_mae_p10_p50_p90": np.quantile(
                by_patient, [0.1, 0.5, 0.9], axis=0
            ).tolist(),
            "paired_mae_delta_ci95_vs_frozen": np.quantile(
                delta[samples].mean(axis=1), [0.025, 0.975], axis=0
            ).tolist(),
            "participants_improved": (delta < 0).sum(axis=0).tolist(),
            "participants_worsened": (delta > 0).sum(axis=0).tolist(),
        }
    return {"participants": len(original), "windows": len(people), "points": result}


def run(args):
    if digest(args.cache) != CACHE_SHA256 or digest(args.native) != NATIVE_SHA256:
        raise ValueError("Research cache or native model integrity failure")
    with np.load(args.cache, allow_pickle=False) as archive:
        data = dict(archive.items())
    if set(data["cohort"]) != {"T1D-UOM", "BrisT1D-Open", "D1NAMO"}:
        raise ValueError("Unexpected cohorts")
    cal = data["cohort"] == "T1D-UOM"
    cutoff, radii = calibrate(
        data["target"][cal], data["points"][cal], data["predictors"][cal, 0], data["subject"][cal]
    )
    results = {}
    for cohort in ("BrisT1D-Open", "D1NAMO"):
        select = data["cohort"] == cohort
        point, target, last, people = (
            data[key][select] for key in ("points", "target", "last", "subject")
        )
        result = scores(point, target, last, people)
        volatility = data["predictors"][select, 0]
        original = data["original"]
        result["intervals"] = {
            name: intervals(point, target, size, people, original)
            for name, size in [
                ("original", original),
                ("calibrated_global", radii[0]),
                ("calibrated_variability", radii[1 + (volatility > cutoff).astype(int)]),
            ]
        }
        results[cohort + "_five"] = result

    from native_abbott_followup import dataset, read_shanghai
    from validate_ddatswhr import read_sensor

    artifact = json.loads(args.native.read_bytes())
    native_sources = {
        "Shanghai": read_shanghai(args.shanghai),
        "Dutch": read_sensor(args.dutch, "Abbott")[0],
    }
    for cohort, sources in native_sources.items():
        data_native, counts = dataset(sources, artifact, cohort)
        result = scores(
            data_native["points"],
            data_native["target"],
            data_native["last"],
            data_native["subject"],
        )
        result["window_counts"] = dict(counts)
        results[cohort + "_fifteen"] = result

    return {
        "protocol": "archit-cadence-uncertainty-1",
        "seed": SEED,
        "horizons_minutes": [30, 60, 90, 120],
        "calibration_cohort": "T1D-UOM",
        "calibration_windows": int(cal.sum()),
        "calibration_participants": len(np.unique(data["subject"][cal])),
        "point_model_hashes": json.loads(data["point_model"].item()),
        "source_hashes": json.loads(data["sources"].item()),
        "cache_sha256": CACHE_SHA256,
        "native_sha256": NATIVE_SHA256,
        "cohorts_previously_studied": True,
        "clinical_use_authorized": False,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "native", "shanghai", "dutch", "archived_tools", "output"):
        parser.add_argument("--" + key.replace("_", "-"), type=Path, required=True)
    args = parser.parse_args()
    sys.path[:0] = [str(args.archived_tools), str(args.archived_tools / "support")]
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(run(args), output, indent=2, allow_nan=False)
        output.write("\n")
