"""Draw the interval, personalization and retrieval comparisons from published aggregates."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

QUAL = Path(__file__).resolve().parents[2]


def read(name: str) -> dict:
    return json.loads((QUAL / name).read_bytes())


def draw(output: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), layout="constrained")
    bris = read("forecast/results/comparison.json")["results"]["BrisT1D-Open_five"]["intervals"]
    for key, title in [
        ("original", "Development radius"),
        ("calibrated_variability", "Variability-adjusted"),
    ]:
        axes[0].plot([30, 60, 90, 120], bris[key]["mean_width"], marker="o", label=title)
    axes[0].set(
        title="Bristol · interval width",
        ylabel="Mean width (mg/dL)",
        xlabel="Minutes",
        xticks=[30, 60, 90, 120],
    )
    for i, cohort in enumerate(["manchester", "bristol"]):
        result = read("advanced/personalization/results/" + cohort + ".json")
        keys = ["locked", "half", "monitored_half"]
        y = [result["methods"][k]["delta_vs_population"][-1] for k in keys]
        axes[1].bar([x + i * 0.35 for x in range(3)], y, width=0.35, label=cohort.capitalize())
    axes[1].axhline(0, color="black", linewidth=0.6)
    axes[1].set(
        title="Personalization · 120 min",
        ylabel="MAE change vs population (mg/dL)",
        xticks=[0.175, 1.175, 2.175],
        xticklabels=["Locked", "Half", "Monitored\nhalf"],
    )
    held = read("memory/synthetic-results.json")["held_out"]["profiles"]
    for i, (key, title) in enumerate(
        [("primary", "Contextual target"), ("secondary", "Nutrition target")]
    ):
        vals = [
            held[k]["metrics"][key + "_ndcg_at_k"] for k in ["structured-v1", "observed-context-v1"]
        ]
        axes[2].bar([x + i * 0.35 for x in range(2)], vals, width=0.35, label=title)
    axes[2].set(
        title="Synthetic memory · 48 queries",
        ylabel="nDCG@3",
        ylim=(0, 1),
        xticks=[0.175, 1.175],
        xticklabels=["Structured", "Observed\ncontext"],
    )
    for a in axes:
        a.grid(axis="y", alpha=0.18)
        a.legend(fontsize=8)
    fig.savefig(output, dpi=220)
    plt.close(fig)


if __name__ == "__main__":
    draw(Path(__file__).with_name("component-comparisons.png"))
