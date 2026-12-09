"""Rehearse scheduled evaluation with fictional enrollments, sensors and custody logs."""

import argparse
import hashlib
import json
import math
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from t1d_forecasting.contracts import HORIZONS, ForecastPoint
from t1d_forecasting.prospective import (
    Attempt,
    AttemptLog,
    Enrollment,
    Group,
    Observations,
    Protocol,
    Receipt,
    ReceiptLog,
    SensorRevision,
    Source,
    evaluate,
    sensor_snapshot_digest,
)

START = datetime(2025, 3, 1, 12, tzinfo=UTC)
MODEL = hashlib.sha256(b"fictional-last-value-plus-one;v1;width=20mgdl").hexdigest()
FILES = ("registration.json", "attempts.json", "receipts.json", "observations.json")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def protocol(cadence: int) -> Protocol:
    group = Group.model_validate(
        dict(
            name="synthetic-device",
            cadence_minutes=cadence,
            source=Source(id=UUID(int=12), version="fictional-v1"),
            history_readings=3,
            max_history_hours=2,
            max_issue_delay_seconds=120,
            minimum_participants=5,
            minimum_matched_per_participant=1,
            minimum_issued_fraction=0.9,
            minimum_matched_fraction=0.9,
            reference_widths=(20.0,) * 4,
        )
    )
    return Protocol(
        version="phase06-cgm-shadow-v1",
        study_id=UUID(int=17),
        model_sha256=MODEL,
        evidence_kind="synthetic",
        sealed_at=START - timedelta(days=2),
        review_at=START + timedelta(days=1),
        groups=(group,),
        enrollments=tuple(
            Enrollment(
                participant=UUID(int=100 + i),
                group=group.name,
                start=START,
                attempts=4,
                stride_minutes=cadence,
            )
            for i in range(6)
        ),
    )


def measurement(entry: Enrollment, group: Group, index: int) -> SensorRevision:
    when = entry.start + timedelta(minutes=group.cadence_minutes * index)
    return SensorRevision(
        id=UUID(int=entry.participant.int * 1000 + 100 + index),
        participant=entry.participant,
        source=group.source,
        revision=1,
        event_time=when,
        available_at=when + timedelta(seconds=15),
        unit="mg/dL",
        quality="accepted",
        valid_sensor=True,
        value=140 + round(10 * math.sin(index / 4 + entry.participant.int), 2),
    )


def capture(entry: Enrollment, group: Group, index: int, abstain: bool) -> Attempt:
    history = [measurement(entry, group, i) for i in range(index - 2, index + 1)]
    last = history[-1]
    assert last.value is not None
    center = last.value + 1
    return Attempt(
        participant=entry.participant,
        anchor=last.event_time,
        input_cutoff=last.available_at,
        model_sha256=MODEL,
        input_snapshot_sha256=sensor_snapshot_digest(history),
        input_revisions=tuple(row.id for row in history),
        abstention="missing-inputs" if abstain else None,
        points=()
        if abstain
        else tuple(
            ForecastPoint(
                horizon_minutes=h,
                target_time=last.event_time + timedelta(minutes=h),
                glucose_mg_dl=center,
                lower_mg_dl=center - 10,
                upper_mg_dl=center + 10,
            )
            for h in HORIZONS
        ),
    )


def generate(directory: Path, cadence: int, disrupted: bool, withdraw_last: bool) -> str:
    """Publish a new synthetic fixture directory only after every role has finished."""
    if directory.exists():
        raise FileExistsError(directory)
    registered = protocol(cadence)
    registration = registered.model_dump_json().encode()
    common = dict(study_id=registered.study_id, protocol_sha256=sha(registration))
    attempts = []
    receipts = []
    observations = []
    group = registered.groups[0]
    for index, entry in enumerate(registered.enrollments):
        if withdraw_last and entry == registered.enrollments[-1]:
            continue
        for i in range(entry.attempts):
            if disrupted and index == 0 and i == 0:
                continue
            attempt = capture(entry, group, i, disrupted and (index, i) == (2, 1))
            attempts.append(attempt)
            if not (disrupted and (index, i) == (1, 0)):
                delay = 180 if disrupted and (index, i) == (3, 0) else 30
                receipts.append(
                    Receipt(
                        participant=entry.participant,
                        anchor=attempt.anchor,
                        committed_at=attempt.anchor + timedelta(seconds=delay),
                        attempt_sha256=attempt.digest(),
                    )
                )
        for i in range(-2, entry.attempts + 120 // cadence):
            if not (disrupted and index == 0 and i == entry.attempts - 1 + 120 // cadence):
                observations.append(measurement(entry, group, i))
    payloads = (
        registration,
        AttemptLog.model_validate({**common, "forecasts": attempts}).model_dump_json().encode(),
        ReceiptLog.model_validate({**common, "receipts": receipts}).model_dump_json().encode(),
        Observations.model_validate({**common, "readings": observations})
        .model_dump_json()
        .encode(),
    )
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "fixture"
        stage.mkdir()
        hashes = {}
        for name, data in zip(FILES, payloads, strict=True):
            (stage / name).write_bytes(data)
            hashes[name] = sha(data)
        seal = json.dumps(
            {
                "files": hashes,
                "withdrawn": [str(registered.enrollments[-1].participant)] if withdraw_last else [],
            },
            sort_keys=True,
        ).encode()
        (stage / "custody.json").write_bytes(seal)
        stage.rename(directory)
    return sha(seal)


def review(directory: Path, pin: str) -> dict:
    seal = (directory / "custody.json").read_bytes()
    if sha(seal) != pin:
        raise ValueError("Independent custody pin mismatch")
    manifest = json.loads(seal)
    data = {name: (directory / name).read_bytes() for name in FILES}
    if {name: sha(value) for name, value in data.items()} != manifest["files"]:
        raise ValueError("Evidence digest mismatch")
    reg = Protocol.model_validate_json(data[FILES[0]])
    if reg != protocol(reg.groups[0].cadence_minutes):
        raise ValueError("Only the registered fictional study is supported")
    attempts = AttemptLog.model_validate_json(data[FILES[1]])
    receipts = ReceiptLog.model_validate_json(data[FILES[2]])
    observations = Observations.model_validate_json(data[FILES[3]])
    withdrawn = {UUID(i) for i in manifest["withdrawn"]}
    if not withdrawn.issubset(e.participant for e in reg.enrollments) or any(
        r.participant in withdrawn
        for rows in (attempts.forecasts, receipts.receipts, observations.readings)
        for r in rows
    ):
        raise ValueError("Withdrawal membership mismatch")
    # Preserve the sealed evaluator denominator and disclose the available-consent denominator.
    result = evaluate(reg, sha(data[FILES[0]]), attempts, receipts, observations)
    total = sum(e.attempts for e in reg.enrollments)
    removed = sum(e.attempts for e in reg.enrollments if e.participant in withdrawn)
    return {
        "protocol": "synthetic-shadow-rehearsal-v1",
        "scheduled": total,
        "withdrawn_opportunities": removed,
        "scheduled_nonwithdrawn": total - removed,
        "missing_nonwithdrawn_attempts": total - removed - len(attempts.forecasts),
        "review": result,
        "custody": "fictional-separate-files-single-process",
        "independent_participant_evidence": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("directory", type=Path)
    gen.add_argument("--cadence", type=int, choices=(5, 15), required=True)
    gen.add_argument("--disrupted", action="store_true")
    gen.add_argument("--withdraw-last", action="store_true")
    score = sub.add_parser("review")
    score.add_argument("directory", type=Path)
    score.add_argument("--pin", required=True)
    score.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "generate":
        print(generate(args.directory, args.cadence, args.disrupted, args.withdraw_last))
    else:
        result = review(args.directory, args.pin)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    main()
