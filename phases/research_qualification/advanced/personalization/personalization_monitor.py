"""Participant-balanced, offline monitoring of previously frozen forecasts."""

import argparse
import hashlib
import importlib.util
import json
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
from evaluate import _selected, patient_tracks
from readiness_study import PROFILE_SHA256, locked_profile
from t1d_forecasting.analogue_models import predict_frozen
from t1d_forecasting.analogues import add_analogue_features
from t1d_forecasting.history_model import factor_masks
from t1d_forecasting.windows import make_windows
from uom import ARCHIVE_SHA256, read_official_uom

BRISTOL_HASH = "aae96c5dee7cb67c6a7cabe5d3e22fb10f9140eb7f97bffa86f7e8e335233a5e"
READER_HASH = "237036e62f353c0c33a52eb7902d0d3d7e2cff7ceaf9b87374e0d44872576f62"
HORIZONS = [30, 60, 90, 120]
SUPPORT = 12
SPAN = timedelta(days=7)
SPACING = timedelta(minutes=120)


def monitor(rows, paired_errors):
    """A single participant's queries in order. Only mature sampled losses can inform a gate."""
    if not rows or len({r.scope for r in rows}) != 1:
        raise ValueError("One nonempty participant track required")
    if any(a.cutoff >= b.cutoff for a, b in zip(rows, rows[1:], strict=False)):
        raise ValueError("Strict chronological order required")
    delta = np.asarray(paired_errors, dtype=float)
    if delta.shape != (len(rows), 4):
        raise ValueError("Four paired differences required per opportunity")
    gates = np.zeros_like(delta, dtype=bool)
    sizes = np.zeros(len(rows), dtype=int)
    loss_balance = np.zeros_like(delta)
    sampled = []
    last = None
    for i, row in enumerate(rows):
        now = row.cutoff
        sampled = [j for j in sampled if rows[j].cutoff > now - SPAN]
        visible = [
            j
            for j in sampled
            if rows[j].label_available_at is not None
            and max(rows[j].label_end, rows[j].label_available_at) <= now
            and np.isfinite(delta[j]).all()
        ]
        sizes[i] = len(visible)
        if len(visible) >= SUPPORT:
            sample = delta[visible]
            gates[i] = sample.mean(axis=0) < 0
            loss_balance[i] = np.mean(sample < 0, axis=0)
        if last is None or now - last >= SPACING:
            last = now
            if row.partition != "testing":
                sampled.append(i)
    return gates, sizes, loss_balance


def patient(rows, base, locked, locked_radius, pop_radius, context_support):
    target = np.array([r.targets for r in rows])
    pop_loss = np.abs(base - target)
    locked_loss = np.abs(locked - target)
    gates, sizes, balance = monitor(rows, locked_loss - pop_loss)
    half = base + 0.5 * (locked - base)
    features = np.array([r.features for r in rows])
    factors = factor_masks(features)
    descr = {
        "warm_span_days": (rows[-1].cutoff - rows[0].cutoff).total_seconds() / 86400,
        "eligible_warm_windows": len(rows),
        "median_mature_nonoverlapping_origins_last_week": float(np.median(sizes)),
        "fraction_with_monitor_support": float(np.mean(sizes >= SUPPORT)),
        "fraction_context_supported": float(np.mean(context_support)),
        "fraction_carbs_recorded": float(np.mean(factors["carbs"])),
        "fraction_sleep_recorded": float(np.mean(factors["sleep_hours"])),
        "fraction_activity_recorded": float(np.mean(factors["physical_activity"])),
        "fraction_missing_feedback_clock": float(
            np.mean([r.label_available_at is None for r in rows])
        ),
        "fraction_prior_sample_wins_120_given_support": float(
            np.mean(balance[sizes >= SUPPORT, -1])
        )
        if np.any(sizes >= SUPPORT)
        else None,
    }
    methods = {}
    for name, points, width in [
        ("population", base, pop_radius),
        ("locked", locked, locked_radius),
        ("half", half, locked_radius),
        ("monitored_half", np.where(gates, half, base), np.where(gates, locked_radius, pop_radius)),
    ]:
        err = np.abs(points - target)
        methods[name] = {
            "mae": err.mean(axis=0),
            "delta": (err - pop_loss).mean(axis=0),
            "coverage": (err <= width).mean(axis=0),
            "positive_domain_withheld": int(np.any(points - width <= 0, axis=1).sum()),
        }
    return methods, descr, sizes, gates


def collect(rows, points, manifest, profile, people):
    if not rows:
        return 0
    if rows[-1].cutoff < rows[0].cutoff + SPAN and len({r.scope for r in rows}) == 1:
        return len(rows)
    warm, cold = patient_tracks(rows, points, personal_intervals=True)
    base = warm.points("frozen-v5")
    locked = _selected(warm, profile.point_profiles)
    radii = profile.intervals().radii(warm.recent_error)
    indices = defaultdict(list)
    for i, r in enumerate(warm.rows):
        indices[r.scope].append(i)
    for idx in indices.values():
        subset = [warm.rows[i] for i in idx]
        methods, local, sizes, gates = patient(
            subset,
            base[idx],
            locked[idx],
            radii[idx],
            np.array(manifest["calibration_radii"]),
            np.asarray(warm.context_support)[idx],
        )
        people.append(
            (methods, local, len(subset), int((sizes < SUPPORT).sum()), gates.sum(axis=0))
        )
    return len(cold.rows)


def summarize(people):
    if not people:
        raise ValueError("No participants with mature windows")
    result = {}
    for name in people[0][0]:
        rows = [p[0][name] for p in people]
        delta = np.array([r["delta"] for r in rows])
        result[name] = {
            "mae": np.mean([r["mae"] for r in rows], axis=0).tolist(),
            "delta_vs_population": delta.mean(axis=0).tolist(),
            "benefit": (delta < -1e-10).sum(axis=0).tolist(),
            "deterioration": (delta > 1e-10).sum(axis=0).tolist(),
            "unchanged": (np.abs(delta) <= 1e-10).sum(axis=0).tolist(),
            "worst_deterioration_mg_dl": np.maximum(delta.max(axis=0), 0).tolist(),
            "participant_delta_p10_median_p90": np.quantile(
                delta, [0.1, 0.5, 0.9], axis=0
            ).tolist(),
            "macro_coverage": np.mean([r["coverage"] for r in rows], axis=0).tolist(),
            "positive_domain_withheld": sum(r["positive_domain_withheld"] for r in rows),
        }
    subgroups = {}
    for key, mask in [
        ("all", np.ones(len(people), bool)),
        ("locked_120_worsened", np.array([p[0]["locked"]["delta"][-1] > 1e-10 for p in people])),
    ]:
        included = [p[1] for p, keep in zip(people, mask, strict=True) if keep]
        subgroups[key] = {"people": len(included)}
        if len(included) >= 3:
            for field in included[0]:
                vals = [p[field] for p in included if p[field] is not None]
                subgroups[key][field] = {
                    "contributing": len(vals),
                    "median": float(np.median(vals)) if len(vals) >= 3 else None,
                }
    return {
        "people": len(people),
        "eligible_warm_windows": sum(p[2] for p in people),
        "warm_windows_without_monitor_support": sum(p[3] for p in people),
        "monitored_half_permitted_windows": np.sum([p[4] for p in people], axis=0).tolist(),
        "methods": result,
        "history_diagnostics": subgroups,
    }


def main(args):
    profile = locked_profile(args.profile)
    people = []
    if args.cohort == "manchester":
        sources, _ = read_official_uom(args.source)
        windows, _ = make_windows(sources, include_history=True, allow_event_time_replay=True)
        rows = add_analogue_features(windows)
        features = np.array([r.features for r in rows], dtype=np.float32)
        pop, m, hashes = predict_frozen(
            features,
            np.asarray([[r.features[11] * 100] for r in rows]),
            args.history,
            args.analogues,
        )
        profile.verify_models(hashes, m["selected_by_horizon"])
        cold = collect(rows, pop, m, profile, people)
        source_hash = ARCHIVE_SHA256
    else:
        manifest = args.source / "download-manifest.json"
        if (
            hashlib.sha256(manifest.read_bytes()).hexdigest() != BRISTOL_HASH
            or hashlib.sha256(args.bristol_reader.read_bytes()).hexdigest() != READER_HASH
        ):
            raise ValueError("Bristol source manifest or archived reader differs")
        spec = importlib.util.spec_from_file_location("bristol_frozen_reader", args.bristol_reader)
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)
        files = json.loads(manifest.read_bytes())
        cold = 0
        hashes = None
        names = sorted(k for k in files if k.endswith(".csv"))
        if len(names) != 20:
            raise ValueError("Require 20 Bristol source files")
        for name in names:
            source, _ = loader.load_bristol(args.source / name, files[name]["sha256"])
            rows, points, _, m, local_hashes, _, _ = loader.forecast((source,), args)
            if rows:
                profile.verify_models(local_hashes, m["selected_by_horizon"])
                hashes = local_hashes
                cold += collect(rows, points, m, profile, people)
        source_hash = BRISTOL_HASH
    return {
        "version": "offline-deterioration-monitor-v1",
        "cohort": args.cohort,
        "source_sha256": source_hash,
        "model_sha256": hashes,
        "profile_sha256": PROFILE_SHA256,
        "horizons": HORIZONS,
        "cold_windows_outside_warm_comparison": cold,
        "known_time": "retrospective archive replay",
        "study_activation": False,
        **summarize(people),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=["manchester", "bristol"], required=True)
    for k in ["source", "profile", "history", "analogues", "output"]:
        parser.add_argument("--" + k, type=Path, required=True)
    parser.add_argument("--bristol-reader", type=Path)
    opts = parser.parse_args()
    result = main(opts)
    with opts.output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
