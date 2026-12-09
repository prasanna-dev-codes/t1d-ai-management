"""Exercise prospectively timed synthetic forecasts and their ordinary CLI."""

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import TypedDict
from uuid import UUID

import pytest
from pydantic import ValidationError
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
from t1d_forecasting.prospective_cli import main

START = datetime(2026, 1, 2, 12, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
MODEL = "a" * 64


class EvidenceHeader(TypedDict):
    study_id: UUID
    protocol_sha256: str


@dataclass(frozen=True)
class Case:
    protocol: Protocol
    log: AttemptLog
    receipts: ReceiptLog
    observations: Observations

    def report(self) -> dict[str, object]:
        return evaluate(
            self.protocol,
            digest(self.protocol.model_dump_json()),
            self.log,
            self.receipts,
            self.observations,
        )

    def with_attempt(self, attempt: Attempt) -> "Case":
        _, *others = self.log.forecasts
        current, *receipts = self.receipts.receipts
        return replace(
            self,
            log=self.log.model_copy(update={"forecasts": (attempt, *others)}),
            receipts=self.receipts.model_copy(
                update={
                    "receipts": (
                        current.model_copy(update={"attempt_sha256": attempt.digest()}),
                        *receipts,
                    )
                }
            ),
        )


def digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def fixture(*, participants: int = 5, cadence: int = 5, attempts_per_patient: int = 2) -> Case:
    source = Source(id=UUID(int=1), version="fixture-v1")
    assert cadence in {5, 15}
    group = Group.model_validate(
        {
            "name": "abbott-fixture",
            "cadence_minutes": cadence,
            "source": source,
            "history_readings": 3,
            "max_history_hours": 2,
            "max_issue_delay_seconds": 180,
            "minimum_participants": 5,
            "minimum_matched_per_participant": 1,
            "minimum_issued_fraction": 0.90,
            "minimum_matched_fraction": 0.90,
            "reference_widths": [20.0, 20.0, 20.0, 20.0],
        }
    )
    roster = tuple(
        Enrollment(
            participant=UUID(int=value + 11),
            group=group.name,
            start=START,
            attempts=attempts_per_patient,
            stride_minutes=cadence,
        )
        for value in range(participants)
    )
    protocol = Protocol(
        version="phase06-cgm-shadow-v1",
        study_id=UUID(int=2),
        evidence_kind="synthetic",
        model_sha256=MODEL,
        sealed_at=START - timedelta(days=1),
        review_at=START + timedelta(days=1),
        groups=(group,),
        enrollments=roster,
    )
    identity = digest(protocol.model_dump_json())
    attempts, observations, receipts = [], [], []
    for index, person in enumerate(roster):
        readings = {}
        for position in range(-2, attempts_per_patient + 120 // cadence):
            when = START + timedelta(minutes=cadence * position)
            row = SensorRevision(
                id=UUID(int=1000 + index * 1000 + position),
                participant=person.participant,
                source=source,
                revision=1,
                event_time=when,
                available_at=when + MINUTE,
                value=120.0 + position * 2 + index,
                unit="mg/dL",
                quality="accepted",
                valid_sensor=True,
            )
            readings[position] = row
            observations.append(row)
        for anchor in range(attempts_per_patient):
            when = readings[anchor].event_time
            history = [readings[position] for position in range(anchor - 2, anchor + 1)]
            points = []
            for horizon in HORIZONS:
                target = readings[anchor + horizon // cadence]
                value = target.value
                assert value is not None
                points.append(
                    ForecastPoint(
                        horizon_minutes=horizon,
                        target_time=target.event_time,
                        glucose_mg_dl=value + 1,
                        lower_mg_dl=value - 8,
                        upper_mg_dl=value + 8,
                    )
                )
            attempt = Attempt(
                participant=person.participant,
                anchor=when,
                input_cutoff=when + MINUTE,
                model_sha256=MODEL,
                input_snapshot_sha256=sensor_snapshot_digest(history),
                points=tuple(points),
                abstention=None,
                input_revisions=tuple(row.id for row in history),
            )
            attempts.append(attempt)
            receipts.append(
                Receipt(
                    participant=person.participant,
                    anchor=when,
                    committed_at=when + MINUTE * 2,
                    attempt_sha256=attempt.digest(),
                )
            )
    header: EvidenceHeader = {"study_id": protocol.study_id, "protocol_sha256": identity}
    return Case(
        protocol,
        AttemptLog(**header, forecasts=tuple(attempts)),
        ReceiptLog(**header, receipts=tuple(receipts)),
        Observations(**header, readings=tuple(observations)),
    )


@pytest.mark.parametrize("cadence", [5, 15])
def test_synthetic_engineering_pass_cannot_authorize_clinical_use(cadence: int) -> None:
    result = fixture(cadence=cadence).report()
    assert result["aggregate_engineering_gates_met"] is True
    assert result["clinical_use_authorized"] is False
    assert result["evidence_kind"] == "synthetic"


@pytest.mark.parametrize("kind", ["cross-patient", "future", "late", "quarantined-revision"])
def test_invalid_cgm_evidence_fails_even_if_enough_other_rows_remain(kind: str) -> None:
    case = fixture()
    attempt = case.log.forecasts[0]
    rows = case.observations.readings
    anchor = next(row for row in rows if row.id == attempt.input_revisions[-1])
    refs = attempt.input_revisions
    if kind == "cross-patient":
        foreign = next(row for row in rows if row.participant != attempt.participant)
        case = case.with_attempt(
            attempt.model_copy(update={"input_revisions": (*refs, foreign.id)})
        )
    elif kind == "future":
        after = next(
            row
            for row in rows
            if row.participant == attempt.participant
            and row.event_time == attempt.anchor + MINUTE * 5
        )
        case = case.with_attempt(attempt.model_copy(update={"input_revisions": (*refs, after.id)}))
    elif kind == "late":
        newer = anchor.model_copy(update={"available_at": attempt.input_cutoff + MINUTE})
        case = replace(
            case,
            observations=case.observations.model_copy(
                update={"readings": tuple(newer if row == anchor else row for row in rows)}
            ),
        )
    else:
        bad = anchor.model_copy(
            update={"revision": 2, "id": UUID(int=90000), "quality": "quarantined"}
        )
        case = replace(
            case, observations=case.observations.model_copy(update={"readings": (*rows, bad)})
        )
    assert case.report()["aggregate_engineering_gates_met"] is False


def test_later_anchor_correction_does_not_change_historical_input() -> None:
    case = fixture()
    attempt = case.log.forecasts[0]
    rows = case.observations.readings
    anchor = next(row for row in rows if row.id == attempt.input_revisions[-1])
    correction = anchor.model_copy(
        update={
            "revision": 2,
            "id": UUID(int=90000),
            "quality": "quarantined",
            "available_at": attempt.input_cutoff + MINUTE * 60,
        }
    )
    corrected = replace(
        case, observations=case.observations.model_copy(update={"readings": (*rows, correction)})
    )
    assert corrected.report() == case.report()


def test_pinned_input_contents_cannot_change_under_the_same_revision_id() -> None:
    case = fixture()
    identity = case.log.forecasts[0].input_revisions[-1]
    readings = tuple(
        row.model_copy(update={"value": 160.0}) if row.id == identity else row
        for row in case.observations.readings
    )
    altered = replace(
        case, observations=case.observations.model_copy(update={"readings": readings})
    )
    assert altered.report()["aggregate_engineering_gates_met"] is False


@pytest.mark.parametrize("failure", ["coverage", "width", "persistence"])
def test_interval_and_point_gates_are_independent(failure: str) -> None:
    case = fixture()
    attempts = []
    for attempt in case.log.forecasts:
        first, *others = attempt.points
        value = first.glucose_mg_dl
        low, high, estimate = {
            "coverage": (value, value + 2, value),
            "width": (value - 25, value + 25, value),
            "persistence": (value - 1, value + 19, value + 12),
        }[failure]
        altered = first.model_copy(
            update={"lower_mg_dl": low, "upper_mg_dl": high, "glucose_mg_dl": estimate}
        )
        attempts.append(attempt.model_copy(update={"points": (altered, *others)}))
    receipts = tuple(
        stamp.model_copy(update={"attempt_sha256": attempt.digest()})
        for stamp, attempt in zip(case.receipts.receipts, attempts, strict=True)
    )
    altered_case = replace(
        case,
        log=case.log.model_copy(update={"forecasts": tuple(attempts)}),
        receipts=case.receipts.model_copy(update={"receipts": receipts}),
    )
    assert altered_case.report()["aggregate_engineering_gates_met"] is False


@pytest.mark.parametrize("fail", ["missing", "late", "digest", "model", "backdated"])
def test_failed_receipt_cannot_be_dropped_to_improve_score(fail: str) -> None:
    case = fixture()
    first, *other = case.receipts.receipts
    attempt = case.log.forecasts[0]
    if fail == "missing":
        updated = tuple(other)
    elif fail == "model":
        revised = attempt.model_copy(update={"model_sha256": "b" * 64})
        case = case.with_attempt(revised)
        updated = case.receipts.receipts
    else:
        updates: dict[str, dict[str, object]] = {
            "late": {"committed_at": attempt.anchor + MINUTE * 30},
            "digest": {"attempt_sha256": "b" * 64},
            "backdated": {"committed_at": attempt.input_cutoff - MINUTE},
        }
        updated = (first.model_copy(update=updates[fail]), *other)
    modified = replace(case, receipts=case.receipts.model_copy(update={"receipts": updated}))
    assert modified.report()["aggregate_engineering_gates_met"] is False


def test_missing_targets_after_review_reduce_matched_fraction() -> None:
    case = fixture()
    readings = tuple(
        row.model_copy(update={"available_at": case.protocol.review_at + MINUTE})
        if row.event_time >= START + MINUTE * 120
        else row
        for row in case.observations.readings
    )
    result = replace(
        case, observations=case.observations.model_copy(update={"readings": readings})
    ).report()
    assert result["aggregate_engineering_gates_met"] is False


def test_underpowered_cohort_never_passes() -> None:
    assert fixture(participants=4).report()["aggregate_engineering_gates_met"] is False


def test_unlogged_and_unscheduled_forecasts_are_rejected() -> None:
    case = fixture()
    one, *other = case.log.forecasts
    removed = replace(case, log=case.log.model_copy(update={"forecasts": tuple(other)}))
    assert removed.report()["aggregate_engineering_gates_met"] is False
    added = replace(case, log=case.log.model_copy(update={"forecasts": (one, one, *other)}))
    with pytest.raises(ValueError, match="Duplicate scheduled"):
        added.report()
    changed = case.with_attempt(one.model_copy(update={"anchor": one.anchor - MINUTE}))
    with pytest.raises(ValueError, match="unscheduled"):
        changed.report()


def test_study_and_device_source_are_pinned() -> None:
    case = fixture()
    with pytest.raises(ValueError, match="study or protocol digest"):
        replace(case, log=case.log.model_copy(update={"study_id": UUID(int=55)})).report()
    first, *rows = case.observations.readings
    modified = first.model_copy(update={"source": Source(id=UUID(int=56), version="fixture-v1")})
    wrong = case.observations.model_copy(update={"readings": (modified, *rows)})
    with pytest.raises(ValueError, match="Unexpected participant, source"):
        replace(case, observations=wrong).report()


def test_invalid_time_and_absent_pen_contract_fail_schema_validation() -> None:
    row = fixture().log.forecasts[0].model_dump()
    with pytest.raises(ValidationError):
        Attempt.model_validate({**row, "input_cutoff": START.replace(tzinfo=None)})
    with pytest.raises(ValidationError):
        Attempt.model_validate({**row, "insulin_on_board": 0})


def test_research_cli_writes_only_aggregate_and_pins_independent_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = fixture()
    output = tmp_path / "report.json"
    args = ["prospective_cli", "--output", str(output)]
    packages = {
        "protocol": case.protocol,
        "forecasts": case.log,
        "receipts": case.receipts,
        "observations": case.observations,
    }
    for label, payload in packages.items():
        data = payload.model_dump_json()
        path = tmp_path / f"{label}.json"
        path.write_bytes(data.encode())
        args.extend((f"--{label}", str(path)))
        if label in {"protocol", "receipts"}:
            args.extend((f"--{label}-sha256", digest(data)))
    monkeypatch.setattr("sys.argv", args)
    assert main() == 0
    content = output.read_text(encoding="utf-8")
    report = json.loads(content)
    assert report["clinical_use_authorized"] is False
    assert report["artifact_reproduction_verified"] is False
    assert report["canonical_visibility_verified"] is False
    assert (
        report["groups"]["abbott-fixture"]["horizons"]["30"]["minimum_lead_seconds_from_receipt"]
        == 1680
    )
    assert report["groups"]["abbott-fixture"]["issued"] == 10
    assert report["groups"]["abbott-fixture"]["horizons"]["30"]["model_mae_mg_dl"] == 1
    assert str(case.protocol.enrollments[0].participant) not in content
    (tmp_path / "receipts.json").write_bytes(b"{}")
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert output.read_text(encoding="utf-8") == content
