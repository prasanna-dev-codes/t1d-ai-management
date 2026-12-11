"""Extract local-only window data with explicit source segments and distinct measured low runs."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from t1d_forecasting.cadence import CGM_COLUMNS, make_cadence_windows
from t1d_forecasting.windows import glucose_segments


def labels(sources, minutes):
    """Map anchors to later observations inside one validated source segment."""
    groups = defaultdict(list)
    for source in sources:
        for e in source.events:
            groups[e.dataset, e.participant, e.partition].append(e)
    offsets = np.array([15, 30, 60, 90, 120]) // minutes
    output = {}
    for scope, events in groups.items():
        for segment in glucose_segments(events, minutes * 60, Counter()):
            if len(segment) <= offsets[-1]:
                continue
            values = np.array([e.value for e in segment])
            low_start = ""
            runs = []
            for e in segment:
                if e.value < 70:
                    low_start = low_start or e.time.isoformat()
                else:
                    low_start = ""
                runs.append(low_start)
            for i, e in enumerate(segment[: -offsets[-1]]):
                positions = i + offsets
                short = segment[positions[0]]
                valid_short = abs((short.time - e.time).total_seconds() - 900) <= 5
                output[(*scope, e.time)] = (
                    values[positions],
                    [runs[j] for j in positions[1:]],
                    valid_short,
                    i + 1,
                )
    return output


def collect(rows, points, radii, sources, minutes):
    index = labels(sources, minutes)
    fields = defaultdict(list)
    for row in rows:
        key = row.dataset, row.participant, row.partition, row.cutoff
        vals, runs, valid_short, history_count = index[key]
        if not np.allclose(vals[1:], row.targets):
            raise ValueError("Target lineage mismatch")
        n = 12 if minutes == 5 else 8
        past = np.asarray(row.features[:n]) * 100
        fields["person"].append(row.scope)
        fields["run"].append([f"{row.partition}|{r}" if r else "" for r in runs])
        fields["target"].append(row.targets)
        fields["short"].append(vals[0] if valid_short else np.nan)
        fields["last"].append(past[-1])
        fields["trend"].append(past[-1] - past[-1 - (15 // minutes)])
        fields["std"].append(np.std(past))
        fields["history_minutes"].append((history_count - 1) * minutes)
        # Nine amount/mask pairs (carbs, bolus and exercise) follow the CGM columns.
        start = 15 if minutes == 5 else CGM_COLUMNS
        fields["context"].append(any(row.features[start + 2 * j + 1] for j in range(9)))
    result = {k: np.asarray(v) for k, v in fields.items()}
    result["point"] = points
    result["radius"] = np.broadcast_to(radii, points.shape)
    return result


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def t1gduja(path):
    """Read the original timestamped single-participant release with its recorded UTC offsets."""
    from t1d_forecasting.datasets import OfflineEvent, SourceData, number

    checksum = sha(path)
    if checksum != "c428d39fd4816eaa1a2d379b6ad9e168f5116ab21e31aca3d66985c0c102ccdb":
        raise ValueError("Unexpected T1GDUJA release")
    records = []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["date", "sgv", "utcOffset"]:
            raise ValueError("Unexpected T1GDUJA schema")
        for index, row in enumerate(reader, 2):
            original = datetime.fromisoformat(row["date"])
            offset = int(row["utcOffset"])
            value = number(row["sgv"], positive=True)
            if original.tzinfo is not None or offset not in {60, 120} or value is None:
                continue
            local = original.replace(tzinfo=UTC).astimezone(timezone(timedelta(minutes=offset)))
            records.append(
                OfflineEvent(
                    "t1gduja",
                    "single-release",
                    "device",
                    "glucose",
                    local,
                    row["date"],
                    value,
                    "mg/dL",
                    checksum,
                    index,
                )
            )
    records.sort(key=lambda row: (row.time, row.source_row))
    return (SourceData(tuple(records), 0, checksum),)


def main(args):
    from evaluate import _selected, patient_tracks
    from native_abbott_followup import read_shanghai
    from readiness_study import locked_profile
    from uom import read_official_uom
    from validate_adaptive import d1_sources
    from validate_brist1d import forecast, load_bristol
    from validate_ddatswhr import read_sensor
    from validate_native15 import arrays

    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[4]):
        raise ValueError("Participant-level scratch must remain outside the repository")
    args.output.mkdir(parents=True, exist_ok=True)
    if sha(args.native) != "c01ec24a06a0fc761abd05a3d9a3a62998d10fbfacede5ef1ab5d5fae88ae894":
        raise ValueError("Native artifact digest mismatch")
    if (
        sha(args.analogues / "report.json")
        != "bb5bfdbdb848dc51a9218e6a10af416d40476479226e292ded94d4b61f4b4fde"
    ):
        raise ValueError("v5 manifest digest mismatch")
    artifact = json.loads(args.native.read_bytes())
    manifest = args.bristol / "download-manifest.json"
    if sha(manifest) != "aae96c5dee7cb67c6a7cabe5d3e22fb10f9140eb7f97bffa86f7e8e335233a5e":
        raise ValueError("Bristol source manifest mismatch")
    members = json.loads(manifest.read_bytes())
    sources_by_cohort = [
        ("Manchester", lambda: [read_official_uom(args.uom)[0]], (5,)),
        ("D1NAMO", lambda: [(source,) for source in d1_sources(args.d1)], (5,)),
        ("Dutch", lambda: [read_sensor(args.dutch / "Medtronic.csv", "Medtronic")[0]], (5,)),
        ("T1GDUJA", lambda: [t1gduja(args.t1gduja)], (5,)),
        ("Shanghai", lambda: [read_shanghai(args.shanghai)], (15,)),
        ("DutchAbbott", lambda: [read_sensor(args.dutch / "Abbott.csv", "Abbott")[0]], (15,)),
        (
            "Bristol",
            lambda: (
                (load_bristol(args.bristol / n, members[n]["sha256"])[0],)
                for n in sorted(members)
                if n.endswith(".csv")
            ),
            (5, 15),
        ),
    ]
    profile = locked_profile(args.profile)
    for cohort, batches, cadences in sources_by_cohort:
        gathered = defaultdict(list)
        for source in batches():
            for cadence in cadences:
                if cadence == 5:
                    rows, point, _, spec, hashes, _, _ = forecast(source, args)
                    if not rows:
                        continue
                    profile.verify_models(hashes, spec["selected_by_horizon"])
                    radius = spec["calibration_radii"]
                    if cohort == "Manchester":
                        warm, _ = patient_tracks(rows, point, personal_intervals=True)
                        locked = _selected(warm, profile.point_profiles)
                        personal_radius = profile.intervals().radii(warm.recent_error)
                        gathered["ManchesterWarm5"].append(
                            collect(warm.rows, locked, personal_radius, source, 5)
                        )
                else:
                    rows, _ = make_cadence_windows(tuple(source), native=True)
                    if not rows:
                        continue
                    x, last, _ = arrays(rows, CGM_COLUMNS)
                    point = (
                        last
                        + x @ np.asarray(artifact["coefficient"]).T
                        + np.asarray(artifact["intercept"])
                    )
                    radius = artifact["ridge_radius"]
                gathered[f"{cohort}{cadence}"].append(collect(rows, point, radius, source, cadence))
        for name, parts in gathered.items():
            combined = {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}
            np.savez_compressed(args.output / (name + ".npz"), **combined)
            print(name, len(combined["last"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in [
        "followup",
        "history",
        "analogues",
        "native",
        "profile",
        "bristol",
        "uom",
        "d1",
        "dutch",
        "shanghai",
        "t1gduja",
        "output",
    ]:
        parser.add_argument("--" + key, type=Path, required=True)
    options = parser.parse_args()
    sys.path[:0] = [str(options.followup), str(options.followup / "support")]
    main(options)
