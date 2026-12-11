"""Render the authored history benchmark from its aggregate metrics."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def draw(source: Path, output: Path) -> None:
    rows = json.loads(source.read_bytes())["days"]
    days = [row["days"] for row in rows]
    fig, ax = plt.subplots(figsize=(7.8, 4.4), layout="constrained")
    for operation, label in (
        ("in_memory_revision_selection", "Select scoped revisions"),
        ("in_memory_episode_rebuild", "Rebuild meal episodes"),
        ("prepare_in_memory_manifest", "Prepare eligible forecast manifest"),
    ):
        points = [
            (row["days"], row["operations"][operation]["warm_latency_ms"]["median"])
            for row in rows
            if operation in row["operations"]
        ]
        ax.plot(*zip(*points, strict=True), marker="o", label=label)
    ax.axvspan(5000 / 288, days[-1], color="grey", alpha=0.1)
    ax.text(22, 0.34, "Full capture exceeds\nthe revision limit", fontsize=9, color="0.28")
    ax.set(
        xscale="log",
        yscale="log",
        xlabel="History length (days)",
        ylabel="Median warm computation time (ms)",
        title="Synthetic history processing on Windows",
        xticks=days,
        xticklabels=[str(d) for d in days],
    )
    ax.grid(axis="y", alpha=0.2)
    ax.legend(loc="upper left", fontsize=9)
    fig.savefig(output, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw(args.source, args.output)
