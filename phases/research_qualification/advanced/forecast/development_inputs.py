"""Replay the original v5 pooled split and count outcome imbalance within each fit partition."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from build_inputs import collect, sha
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import add_analogue_features
from t1d_forecasting.datasets import read_azt1d, read_ohio, read_physiocgm
from t1d_forecasting.windows import make_windows, patient_partitions


def main(args):
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[4]):
        raise ValueError("Local participant-level cache required")
    args.output.mkdir(parents=True, exist_ok=True)
    spec = args.analogues / "report.json"
    if sha(spec) != "bb5bfdbdb848dc51a9218e6a10af416d40476479226e292ded94d4b61f4b4fde":
        raise ValueError("Unexpected population baseline")
    total = Counter()
    training = {}
    loaders = {
        "Ohio": lambda: read_ohio(args.ohio, extended_context=True),
        "AZT": lambda: read_azt1d(args.azt),
        "PhysioCGM": lambda: tuple(read_physiocgm(p) for p in sorted(args.physiocgm.glob("*.csv"))),
    }
    for name, load in loaders.items():
        sources = load()
        raw, _ = make_windows(sources, allow_event_time_replay=True, include_history=True)
        partitions = patient_partitions(add_analogue_features(raw))
        total.update({k: len(v) for k, v in partitions.items()})
        fit = np.asarray([r.targets for r in partitions["fit"]])
        training[name] = {
            "fit_windows": len(fit),
            "low_counts": (fit < 70).sum(axis=0).tolist(),
            "high_counts": (fit > 180).sum(axis=0).tolist(),
            "middle_counts": ((fit >= 70) & (fit <= 180)).sum(axis=0).tolist(),
        }
        test = partitions["test"]
        x = np.asarray([r.features for r in test], dtype=np.float32)
        last = np.asarray([[r.features[11] * 100] for r in test])
        p, specification, _ = predict_frozen(x, last, args.history, args.analogues)
        data = collect(test, p, specification["calibration_radii"], sources, 5)
        np.savez_compressed(args.output / (name + "Test5.npz"), **data)
        print(name, len(test), flush=True)
    if dict(total) != json.loads(spec.read_bytes())["role_counts"]:
        raise ValueError("Participant split differs from archived qualification")
    (args.output / "fit-prevalence.json").write_text(
        json.dumps(training, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("output", "history", "analogues", "ohio", "azt", "physiocgm"):
        parser.add_argument("--" + k, required=True, type=Path)
    main(parser.parse_args())
