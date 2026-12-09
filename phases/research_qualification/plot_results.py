"""Generate the research figure from aggregate JSON. Optional dependency matplotlib."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent


def main(output: Path) -> None:
    data = json.loads((ROOT / "forecast/results/comparison.json").read_bytes())["results"]
    horizon = [30, 60, 90, 120]
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4.5), layout="constrained")
    labels = [
        ("BrisT1D-Open_five", "Bristol · 5 min"),
        ("D1NAMO_five", "D1NAMO · 5 min"),
        ("Shanghai_fifteen", "Shanghai · 15 min"),
        ("Dutch_fifteen", "Dutch · 15 min"),
    ]
    for cohort, label in labels:
        left.plot(horizon, data[cohort]["points"]["frozen"]["mae"], marker="o", label=label)
    left.set(title="Frozen point forecasts", ylabel="Participant-balanced MAE (mg/dL)")
    for name, label in [
        ("original", "Development radius"),
        ("calibrated_global", "Manchester, pooled"),
        ("calibrated_variability", "Manchester, by variability"),
    ]:
        values = data["BrisT1D-Open_five"]["intervals"][name]["coverage"]
        right.plot(horizon, [100 * v for v in values], marker="o", label=label)
    right.axhline(90, color="black", linestyle=":", label="Nominal coverage")
    right.set(
        title="Interval transfer to Bristol",
        ylabel="Participant-balanced coverage (%)",
        ylim=(78, 92),
    )
    for axis in (left, right):
        axis.set(xlabel="Forecast horizon (minutes)", xticks=horizon)
        axis.grid(axis="y", alpha=0.2)
        axis.legend(fontsize=8)
    fig.savefig(output, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
