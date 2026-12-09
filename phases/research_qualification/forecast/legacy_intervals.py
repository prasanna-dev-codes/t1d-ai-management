"""Replay the three frozen v1/v2 interval methods on observed Manchester CGM windows."""

import argparse
import json
from pathlib import Path

import numpy as np
from compare import digest, intervals, scores
from t1d_forecasting.windows import FEATURE_NAMES, FEATURE_VERSION, make_windows
from uom import read_official_uom
from xgboost import XGBRegressor


def run(study, results):
    base, unc = results / "three-dataset-v1/pooled", results / "uncertainty-v2/pooled"
    point_spec = json.loads((base / "report.json").read_bytes())
    spec = json.loads((unc / "report.json").read_bytes())
    if point_spec["feature_version"] != FEATURE_VERSION or spec["feature_names"] != list(
        FEATURE_NAMES
    ):
        raise ValueError("Incompatible legacy preprocessing")
    point_path, scale_path = base / "xgb-context.json", unc / "residual-scale.json"
    if (
        digest(point_path) != spec["point_model_sha256"]
        or digest(scale_path) != spec["scale_model_sha256"]
        or digest(point_path) != point_spec["artifact_sha256"]["xgb-context.json"]
    ):
        raise ValueError("Legacy artifact mismatch")
    sources, _ = read_official_uom(study)
    rows, counts = make_windows(sources, allow_event_time_replay=True)
    features = np.asarray([r.features for r in rows], dtype=np.float32)
    actual, people = np.asarray([r.targets for r in rows]), np.asarray([r.scope for r in rows])
    last = features[:, 11].astype(float) * 100
    point_model, scale_model = XGBRegressor(n_jobs=2), XGBRegressor(n_jobs=2)
    point_model.load_model(point_path)
    scale_model.load_model(scale_path)
    points = last[:, None] + point_model.predict(features)
    global_radius = np.asarray(spec["calibration"]["constant_radii"])
    sizes = {
        "whole_patient": np.asarray(point_spec["calibration_radii"]["xgb-context"]),
        "patient_balanced": global_radius,
        "residual_scaled": np.maximum(1.0, scale_model.predict(features))
        * spec["calibration"]["scaled_quantiles"],
    }
    return {
        "archive_sha256": digest(study),
        "method": "frozen-v1-v2-uom-external-replay",
        "point_sha256": digest(point_path),
        "scale_sha256": digest(scale_path),
        "windows": len(rows),
        "participants": len(np.unique(people)),
        "window_counts": counts,
        "points": scores(points, actual, last, people)["points"]["frozen"],
        "intervals": {
            k: intervals(points, actual, r, people, global_radius) for k, r in sizes.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("uom", "results", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    arguments = parser.parse_args()
    result = run(arguments.uom, arguments.results)
    with arguments.output.open("x", encoding="utf8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
