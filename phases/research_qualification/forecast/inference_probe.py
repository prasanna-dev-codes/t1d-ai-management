"""Verified, history-only five-minute research replay and synthetic performance probe."""

import argparse
import hashlib
import json
import math
import platform
import statistics
import time
import tracemalloc
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import ANALOGUE_FEATURE_VERSION, add_analogue_features
from t1d_forecasting.datasets import OfflineEvent, SourceData
from t1d_forecasting.offline_inference import forecast_payload, observed_analogue_features
from t1d_forecasting.windows import make_windows

REPORT = "bb5bfdbdb848dc51a9218e6a10af416d40476479226e292ded94d4b61f4b4fde"


def verified_replay(source, dataset, participant, anchor, history, analogues):
    """Require minimally typed mg/dL history and a single explicit as-of time."""
    visible = []
    for event in source.events:
        if event.scope != (dataset, participant):
            raise ValueError("Mixed research scope")
        if event.time > anchor or event.available_at is not None and event.available_at > anchor:
            continue
        if event.kind == "glucose" and (
            event.unit != "mg/dL"
            or event.value is not None
            and (not math.isfinite(event.value) or event.value <= 0)
        ):
            raise ValueError("Invalid glucose observation")
        visible.append(event)
    if not any(e.kind == "glucose" and e.time == anchor and e.value is not None for e in visible):
        raise ValueError("No observed anchor at requested cutoff")
    if hashlib.sha256((analogues / "report.json").read_bytes()).hexdigest() != REPORT:
        raise ValueError("Unrecognized research model manifest")
    start = time.perf_counter()
    scoped = replace(source, events=tuple(visible))
    features, lineage = observed_analogue_features((scoped,), dataset, participant)
    prepared = time.perf_counter()
    matrix = np.array([features], dtype=np.float32)
    points, report, hashes = predict_frozen(
        matrix, np.asarray([[features[11] * 100]]), history, analogues
    )
    result = forecast_payload(points, np.asarray([report["calibration_radii"]], dtype=float))
    elapsed = time.perf_counter()
    result.update(
        {
            "profile": report["selected_by_horizon"],
            "manifest_sha256": REPORT,
            "weights": hashes,
            "preprocessing": ANALOGUE_FEATURE_VERSION,
            "lineage": lineage,
            "cadence_minutes": 5,
            "availability": "unverified-retrospective-event-time",
        }
    )
    return (
        result,
        features,
        {
            "preparation_ms": (prepared - start) * 1000,
            "load_and_predict_ms": (elapsed - prepared) * 1000,
        },
    )


def synthetic():
    start = datetime(2020, 1, 1)
    events = []
    for i in range(600):
        when = start + timedelta(minutes=5 * i)
        val = round(145 + 15 * math.sin(i / 27) + 3 * math.cos(i / 7), 3)
        events.append(
            OfflineEvent(
                "physiocgm",
                "fictional",
                "test",
                "glucose",
                when,
                when.isoformat(),
                val,
                "mg/dL",
                "a" * 64,
                i + 1,
                available_at=when,
            )
        )
    return SourceData(tuple(events), 0, "a" * 64)


def probe(history, analogues):
    data = synthetic()
    rows, _ = make_windows((data,), include_history=True, allow_event_time_replay=True)
    row = add_analogue_features(rows)[-1]
    # Capture process-cold model loading before repeating the same inputs.
    tracemalloc.start()
    result, features, cold = verified_replay(
        data, "physiocgm", "fictional", row.cutoff, history, analogues
    )
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    np.testing.assert_allclose(row.features, features, atol=1e-7, rtol=0)
    runs = []
    for _ in range(8):
        other, _, timing = verified_replay(
            data, "physiocgm", "fictional", row.cutoff, history, analogues
        )
        if result != other:
            raise ValueError("Non-deterministic inference")
        runs.append(timing)
    return {
        "synthetic": True,
        "fixture_outputs": result,
        "platform": platform.platform(),
        "training_feature_parity": True,
        "features": len(features),
        "cold_instrumented_ms": cold,
        "steady_process_median_ms": {key: statistics.median(r[key] for r in runs) for key in cold},
        "peak_python_traced_bytes": peak,
        "native_allocations_measured": False,
        "model_loaded_per_call": True,
        "timed_repetitions": len(runs),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("history", "analogues", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    result = probe(args.history, args.analogues)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
