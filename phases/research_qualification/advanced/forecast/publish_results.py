"""Render aggregate results into a machine-readable table and manuscript figure."""

import argparse
import csv
import gzip
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def publish(source: Path, prevalence: Path, output: Path) -> None:
    result = json.loads(source.read_bytes())
    result["fit_prevalence"] = json.loads(prevalence.read_bytes())
    # Keep the single-person transfer check inside the authorized local workspace.
    result["undistributed_cohorts"] = {
        name: {"participants": c["participants"], "eligible_windows": c["eligible_windows"]}
        for name, c in result["cohorts"].items()
        if c["participants"] < 3
    }
    result["cohorts"] = {name: c for name, c in result["cohorts"].items() if c["participants"] >= 3}

    def suppress_small_strata(obj):
        if isinstance(obj, list):
            return [suppress_small_strata(v) for v in obj]
        if isinstance(obj, dict):
            if "windows" in obj and "participants" in obj and obj["participants"] < 3:
                return {
                    "windows": obj["windows"],
                    "participants": obj["participants"],
                    "subgroup_metrics_withheld": True,
                }
            return {k: suppress_small_strata(v) for k, v in obj.items()}
        return obj

    result = suppress_small_strata(result)
    output.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    (output / "aggregate.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    with (output / "cohort-horizon.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "cohort",
                "minutes",
                "method",
                "eligible",
                "issued",
                "participants",
                "macro_mae",
                "macro_bias",
                "median_bias",
                "macro_coverage",
                "mean_width_mg_dl",
                "eligible_low_windows",
                "issued_low_windows",
                "true_positive_low_windows",
                "false_positive_low_windows",
                "issued_distinct_low_runs",
                "detected_distinct_low_runs",
            ]
        )
        for cohort, c in sorted(result["cohorts"].items()):
            for method, v in c["points"].items():
                for h, b in zip(result["horizons_minutes"], v["by_horizon"], strict=True):
                    a = b["all"]
                    o = b["observed_lows"]
                    writer.writerow(
                        [
                            cohort,
                            h,
                            method,
                            c["eligible_windows"],
                            v["issued"],
                            c["participants"],
                            *[
                                round(a[k], 5)
                                for k in [
                                    "macro_mae",
                                    "macro_bias",
                                    "median_bias",
                                    "macro_coverage",
                                    "macro_width",
                                ]
                            ],
                            *[
                                o[k]
                                for k in [
                                    "eligible_low_windows",
                                    "issued_low_windows",
                                    "issued_low_true_positive_windows",
                                    "issued_point_false_positive_windows",
                                    "issued_distinct_low_runs",
                                    "detected_distinct_low_runs",
                                ]
                            ],
                        ]
                    )
    fig, axes = plt.subplots(1, 2, figsize=(10.3, 4.6), layout="constrained")
    for name, label in [
        ("ManchesterWarm5", "Manchester, locked personal"),
        ("Bristol5", "Bristol, frozen"),
        ("Bristol15", "Bristol, native 15 min"),
        ("Shanghai15", "Shanghai, native 15 min"),
    ]:
        mids = result["cohorts"][name]["points"]["frozen"]["by_horizon"]
        vals = [e["observed_lows"] for e in mids]
        axes[0].plot(
            result["horizons_minutes"],
            [100 * v["detected_distinct_low_runs"] / v["eligible_distinct_low_runs"] for v in vals],
            marker="o",
            label=label,
        )
    for name, label in [
        ("Bristol5", "Bristol"),
        ("Manchester5", "Manchester"),
        ("D1NAMO5", "D1NAMO"),
    ]:
        sel = result["cohorts"][name]["selective"]
        for gate, style in [("robust", "-"), ("disagreement", "--")]:
            pts = [sel[f"{gate}_q{level}"] for level in [50, 75, 90, 95]] + [sel["positive_domain"]]
            color = {"Bristol": "#15785d", "D1NAMO": "#b64a31", "Manchester": "#3b5da9"}[label]
            axes[1].plot(
                [100 * p["issuance"] for p in pts],
                [p["issued_accuracy"]["macro_mae"][-1] for p in pts],
                marker=".",
                linestyle=style,
                color=color,
                label=f"{label}, {gate}",
            )
    axes[0].set(
        title="Forecasts crossing the low band",
        xlabel="Nominal horizon (minutes)",
        ylabel="Eligible measured low runs detected (%)",
        xticks=result["horizons_minutes"],
    )
    axes[1].set(
        title="120-minute selective forecasting",
        xlabel="Eligible windows issued (%)",
        ylabel="Issued participant-balanced MAE (mg/dL)",
    )
    for ax in axes:
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=7)
    fig.savefig(output / "forecast-reliability.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["source", "prevalence", "output"]:
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    publish(args.source, args.prevalence, args.output)
