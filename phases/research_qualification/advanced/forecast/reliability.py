"""Aggregate retrospective forecast reliability without exporting participant records."""

import argparse
import json
from pathlib import Path

import numpy as np

HORIZONS = (30, 60, 90, 120)
LEVELS = (0.50, 0.75, 0.90, 0.95)


def mass(person):
    _, ix, n = np.unique(person, return_inverse=True, return_counts=True)
    return 1.0 / n[ix]


def percentiles(values, weights, qs):
    order = np.argsort(values, kind="stable")
    cdf = np.cumsum(weights[order])
    return values[order][np.searchsorted(cdf, np.asarray(qs) * cdf[-1])]


def inputs(d):
    return np.column_stack((d["last"], d["trend"], d["std"]))


def distances(d, centre, spread):
    robust = np.max(np.abs(inputs(d) - centre) / spread, axis=1)
    disagreement = np.max(np.abs(d["point"] - d["last"][:, None]), axis=1)
    return {"robust": robust, "disagreement": disagreement}


def fit_ref(d):
    w = mass(d["person"])
    q = np.array([percentiles(v, w, [0.25, 0.50, 0.75]) for v in inputs(d).T])
    centre = q[:, 1]
    spread = q[:, 2] - q[:, 0]
    if np.any(spread <= 0):
        raise ValueError("No robust calibration support")
    scores = distances(d, centre, spread)
    short = d["short"]
    good = np.isfinite(short)
    short_errors = np.abs(short[good] - (d["last"][good] + 0.5 * d["trend"][good]))
    return (
        centre,
        spread,
        {k: percentiles(v, w, LEVELS) for k, v in scores.items()},
        float(percentiles(short_errors, mass(d["person"][good]), [0.90])[0]),
    )


def means(values, person):
    return np.array([values[person == p].mean(axis=0) for p in np.unique(person)])


def macro(values, person):
    return means(values, person).mean(axis=0)


def basic(point, target, person):
    if len(target) == 0:
        return None
    err = point - target
    return {
        "windows": len(target),
        "participants": len(np.unique(person)),
        "macro_mae": macro(abs(err), person),
        "macro_bias": macro(err, person),
    }


def band(m):
    return {"low": m < 70, "middle": (m >= 70) & (m <= 180), "high": m > 180}


def detail(d, p, j, mask, centre):
    y = d["target"][:, j]
    if not mask.any():
        return None
    y = y[mask]
    x = p[mask, j]
    r = d["radius"][mask, j]
    people = d["person"][mask]
    s = basic(x, y, people)
    participant_mae = means(np.abs(x - y), people)
    s.update(
        median_bias=float(np.median(x - y)),
        macro_coverage=macro(abs(x - y) <= r, people),
        macro_width=macro(2 * r, people),
        toward_reference_fraction=macro(abs(x - centre) < abs(y - centre), people),
        participant_mae_p10_p50_p90=np.quantile(participant_mae, [0.1, 0.5, 0.9]),
    )
    return s


def low_runs(people, run, pred, actual, issued):
    """One hit per distinct measured low run, irrespective of repeated forecast windows."""
    low = actual < 70
    if np.any(run[low] == ""):
        raise ValueError("Every low outcome needs a known source-segment run")

    def ids(mask):
        return set(zip(people[mask].tolist(), run[mask].tolist(), strict=True))

    selected = issued & low
    hit = selected & (pred < 70)
    return {
        "eligible_low_windows": int(low.sum()),
        "issued_low_windows": int(selected.sum()),
        "issued_low_true_positive_windows": int(hit.sum()),
        "issued_point_false_positive_windows": int((issued & ~low & (pred < 70)).sum()),
        "eligible_distinct_low_runs": len(ids(low)),
        "issued_distinct_low_runs": len(ids(selected)),
        "detected_distinct_low_runs": len(ids(hit)),
        "participants_with_issued_lows": len(np.unique(people[selected])),
    }


def candidate_points(d):
    last = d["last"][:, None]
    # Freeze continuation at 30 minutes. Each horizon here is >=30.
    cont = last + 0.5 * d["trend"][:, None] * np.minimum(2, np.asarray(HORIZONS) / 15)
    return {
        "frozen": d["point"],
        "persistence": np.broadcast_to(last, d["point"].shape),
        "damped_trend_blend": 0.5 * d["point"] + 0.5 * cont,
    }


def selection_summary(d, issued):
    y = d["target"]
    p = d["point"]
    person = d["person"]
    rate = means(issued, person)
    result = {
        "eligible": len(issued),
        "issued": int(issued.sum()),
        "withheld": int((~issued).sum()),
        "issuance": float(issued.mean()),
        "participant_issuance_min_median_max": np.quantile(rate, [0, 0.5, 1]),
        "issued_accuracy": basic(p[issued], y[issued], person[issued]),
        "withheld_accuracy": basic(p[~issued], y[~issued], person[~issued]),
        "issued_interval_coverage": None,
        "issued_interval_width": None,
    }
    if issued.any():
        result.update(
            issued_interval_coverage=macro(
                abs(p[issued] - y[issued]) <= d["radius"][issued], person[issued]
            ),
            issued_interval_width=macro(2 * d["radius"][issued], person[issued]),
        )
    result["outcomes"] = []
    for j in range(4):
        low = y[:, j] < 70
        bands = {}
        for name, mask in band(y[:, j]).items():
            kept = mask & issued
            bands[name] = {
                "eligible": int(mask.sum()),
                "issued": int(kept.sum()),
                "macro_issued_mae": None
                if len(np.unique(person[kept])) < 3
                else macro(abs(p[kept, j] - y[kept, j]), person[kept]),
            }
        result["outcomes"].append(
            {
                "low_windows_detected": int((issued & low & (p[:, j] < 70)).sum()),
                "eligible_low_windows": int(low.sum()),
                "by_outcome": bands,
            }
        )
    return result


def evaluate(d, ref, minutes):
    centre, spread, cuts, short_r = ref
    y = d["target"]
    people = d["person"]
    p = d["point"]
    r = d["radius"]
    if p.shape != y.shape or r.shape != y.shape or y.shape != (len(people), 4):
        raise ValueError("Misaligned forecast arrays")
    if not np.isfinite(np.column_stack((p, y, r, inputs(d)))).all() or np.any(r < 0):
        raise ValueError("Invalid forecast arrays")
    pos = (p - r > 0).all(axis=1)
    scores = {}
    by_stratum = {}
    for name, x in candidate_points(d).items():
        issued = (x - r > 0).all(axis=1)
        metrics = basic(x, y, people)
        metrics["issued"] = int(issued.sum())
        paired = means(abs(x - y) - abs(p - y), people)
        rng = np.random.default_rng(42617)
        samples = rng.integers(len(paired), size=(2000, len(paired)))
        metrics["macro_mae_delta_vs_frozen_ci95"] = np.quantile(
            paired[samples].mean(axis=1), [0.025, 0.975], axis=0
        )
        metrics["participants_improved_vs_frozen"] = (paired < 0).sum(axis=0)
        metrics["participants_worsened_vs_frozen"] = (paired > 0).sum(axis=0)
        metrics["by_horizon"] = []
        for j in range(4):
            entry = {k: detail(d, x, j, mask, centre[0]) for k, mask in band(y[:, j]).items()}
            entry["all"] = detail(d, x, j, np.ones(len(people), dtype=bool), centre[0])
            entry["observed_lows"] = low_runs(people, d["run"][:, j], x[:, j], y[:, j], issued)
            metrics["by_horizon"].append(entry)
        scores[name] = metrics
    strata = {
        "trend_falling": d["trend"] <= -15,
        "trend_rising": d["trend"] >= 15,
        "trend_middle": abs(d["trend"]) < 15,
        "under_3h_contiguous": d["history_minutes"] < 180,
        "at_least_3h_contiguous": d["history_minutes"] >= 180,
        "recorded_context": d["context"],
        "no_recorded_context": ~d["context"],
    }
    strata.update({"starting_" + k: v for k, v in band(d["last"]).items()})
    for name, mask in strata.items():
        by_stratum[name] = [detail(d, p, j, mask, centre[0]) for j in range(4)]
    selective = {"positive_domain": selection_summary(d, pos)}
    if minutes == 5:
        for name, s in distances(d, centre, spread).items():
            for q, c in zip(LEVELS, cuts[name], strict=True):
                selective[f"{name}_q{int(100 * q)}"] = selection_summary(d, pos & (s <= c))
    low120 = y[:, -1] < 70
    low_conditions = {}
    for name, mask in strata.items():
        low_conditions[name] = detail(d, p, 3, low120 & mask, centre[0])
    short = {}
    valid = np.isfinite(d["short"])
    for name, x in {"persistence": d["last"], "damped_trend": d["last"] + 0.5 * d["trend"]}.items():
        short[name] = basic(x[valid], d["short"][valid], people[valid])
        low = d["short"][valid] < 70
        short[name].update(
            low_windows=int(low.sum()),
            true_positive_windows=int((low & (x[valid] < 70)).sum()),
            false_positive_windows=int((~low & (x[valid] < 70)).sum()),
            high_windows=int((d["short"][valid] > 180).sum()),
            high_true_positive_windows=int(((d["short"][valid] > 180) & (x[valid] > 180)).sum()),
            unscored=int((~valid).sum()),
        )
        if name == "damped_trend" and minutes == 5:
            short[name].update(
                macro_coverage=macro(abs(x[valid] - d["short"][valid]) <= short_r, people[valid]),
                width=2 * short_r,
                positive_domain_issued=int(((x[valid] - short_r) > 0).sum()),
            )
    return {
        "cadence_minutes": minutes,
        "eligible_windows": len(p),
        "participants": len(np.unique(people)),
        "points": scores,
        "frozen_by_input_stratum": by_stratum,
        "low_120_by_input_stratum": low_conditions,
        "selective": selective,
        "experimental_15min": short,
    }


def normalize(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with np.load(args.cache / "Manchester5.npz", allow_pickle=False) as cal:
        ref = fit_ref(cal)
    result = {
        "version": "research-reliability-1",
        "clinical_use_authorized": False,
        "horizons_minutes": HORIZONS,
        "calibration": {
            "cohort": "Manchester5",
            "centre": ref[0],
            "iqr": ref[1],
            "cutoffs": ref[2],
            "short_radius": ref[3],
        },
        "cohorts": {},
    }
    sizes = {
        "AZTTest5": 4572,
        "Bristol15": 9016,
        "Bristol5": 115887,
        "D1NAMO5": 1282,
        "Dutch5": 20750,
        "DutchAbbott15": 9385,
        "Manchester5": 30686,
        "ManchesterWarm5": 28355,
        "OhioTest5": 6550,
        "PhysioCGMTest5": 11678,
        "Shanghai15": 7724,
        "T1GDUJA5": 84,
    }
    files = sorted(args.cache.glob("*.npz"))
    if {p.stem for p in files} != set(sizes):
        raise ValueError("Expected exact cohort membership")
    for p in files:
        with np.load(p, allow_pickle=False) as archive:
            d = dict(archive.items())
        if len(d["person"]) != sizes[p.stem]:
            raise ValueError("Wrong eligible window count")
        result["cohorts"][p.stem] = evaluate(d, ref, 15 if p.stem.endswith("15") else 5)
    transfers = [
        c
        for name, c in result["cohorts"].items()
        if not name.startswith("Manchester") and "Test" not in name
    ]
    result["candidate_transfer_gate"] = all(
        all(
            a < min(b, baseline)
            for a, b, baseline in zip(
                c["points"]["damped_trend_blend"]["macro_mae"],
                c["points"]["frozen"]["macro_mae"],
                c["points"]["persistence"]["macro_mae"],
                strict=True,
            )
        )
        and all(
            new[group]["macro_mae"] <= old[group]["macro_mae"]
            for new, old in zip(
                c["points"]["damped_trend_blend"]["by_horizon"],
                c["points"]["frozen"]["by_horizon"],
                strict=True,
            )
            for group in ("low", "high")
            if new[group] is not None
        )
        and c["points"]["damped_trend_blend"]["issued"] >= c["points"]["frozen"]["issued"]
        for c in transfers
    )

    def passes(gate, reference):
        return (
            gate["issuance"] >= 0.9
            and all(
                a < b
                for a, b in zip(
                    gate["issued_accuracy"]["macro_mae"],
                    reference["issued_accuracy"]["macro_mae"],
                    strict=True,
                )
            )
            and all(
                a["low_windows_detected"] >= b["low_windows_detected"]
                for a, b in zip(gate["outcomes"], reference["outcomes"], strict=True)
            )
        )

    result["support_transfer_gate"] = {
        name: all(
            passes(c["selective"][name], c["selective"]["positive_domain"])
            for c in transfers
            if c["cadence_minutes"] == 5
        )
        for name in result["cohorts"]["Bristol5"]["selective"]
        if name != "positive_domain"
    }
    result["profile_decision"] = (
        "eligible for further offline study"
        if result["candidate_transfer_gate"]
        else "retain offline frozen baseline; no release change"
    )
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, default=normalize, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
