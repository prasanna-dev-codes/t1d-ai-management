"""Offline qualification of time-pinned CGM-only shadow forecasts."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from math import sqrt
from statistics import mean
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from t1d_forecasting.contracts import (
    HORIZONS,
    ForecastContract,
    ForecastPoint,
    Horizon,
    Reading,
    Time,
)

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Label = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")]
Width = Annotated[float, Field(ge=0.000001, le=1000, allow_inf_nan=False)]
Fraction = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
Key = tuple[UUID, datetime]
MAX_OPPORTUNITIES = 100_000
COVERAGE_GOAL = 0.90
MAX_WIDTH_RATIO = 1.25


class Source(ForecastContract):
    id: UUID
    version: Label


class Group(ForecastContract):
    name: Label
    cadence_minutes: Literal[5, 15]
    source: Source
    history_readings: int = Field(ge=2, le=576)
    max_history_hours: int = Field(ge=2, le=168)
    max_issue_delay_seconds: int = Field(ge=0, lt=1800)
    minimum_participants: int = Field(ge=5, le=10000)
    minimum_matched_per_participant: int = Field(gt=0, le=10000)
    minimum_issued_fraction: Fraction
    minimum_matched_fraction: Fraction
    # Published order is 30, 60, 90 and 120 minutes, all expressed in mg/dL.
    reference_widths: tuple[Width, Width, Width, Width]

    @model_validator(mode="after")
    def history_in_range(self) -> "Group":
        if (self.history_readings - 1) * self.cadence_minutes > self.max_history_hours * 60:
            raise ValueError("Required history exceeds the pinned lookback")
        return self


class Enrollment(ForecastContract):
    participant: UUID
    group: Label
    start: Time
    attempts: int = Field(ge=1, le=10000)
    stride_minutes: int = Field(ge=5, le=1440)


class Protocol(ForecastContract):
    version: Literal["phase06-cgm-shadow-v1"]
    study_id: UUID
    evidence_kind: Literal["synthetic", "prospective-shadow"]
    model_sha256: Digest
    sealed_at: Time
    review_at: Time
    groups: tuple[Group, ...] = Field(min_length=1, max_length=32)
    enrollments: tuple[Enrollment, ...] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def valid_schedule(self) -> "Protocol":
        by_group = {group.name: group for group in self.groups}
        if len(by_group) != len(self.groups):
            raise ValueError("Duplicate group")
        if len({e.participant for e in self.enrollments}) != len(self.enrollments):
            raise ValueError("Duplicate study enrollment")
        if sum(e.attempts for e in self.enrollments) > MAX_OPPORTUNITIES:
            raise ValueError("Study exceeds evaluation limit")
        for enrollment in self.enrollments:
            group = by_group.get(enrollment.group)
            latest = enrollment.start + timedelta(
                minutes=(enrollment.attempts - 1) * enrollment.stride_minutes + max(HORIZONS)
            )
            if (
                group is None
                or enrollment.stride_minutes % group.cadence_minutes
                or enrollment.attempts < group.minimum_matched_per_participant
                or not self.sealed_at < enrollment.start
                or not latest <= self.review_at
            ):
                raise ValueError("Invalid enrollment schedule")
        return self


class SensorRevision(Reading):
    participant: UUID
    source: Source
    revision: int = Field(ge=1, le=100000)

    @model_validator(mode="after")
    def available_after_measurement(self) -> "SensorRevision":
        if self.available_at < self.event_time:
            raise ValueError("CGM availability precedes measurement")
        return self

    def observed_mg_dl(self) -> float | None:
        if self.quality != "accepted" or not self.valid_sensor or self.quality_flags:
            return None
        if self.value is None:
            return None
        mg_dl = self.value if self.unit == "mg/dL" else self.value / 0.0555
        return mg_dl if mg_dl <= 1000 else None


class Attempt(ForecastContract):
    participant: UUID
    anchor: Time
    input_cutoff: Time
    model_sha256: Digest
    input_snapshot_sha256: Digest | None
    input_revisions: tuple[UUID, ...] = Field(max_length=2016)
    points: tuple[ForecastPoint, ...] = Field(max_length=4)
    abstention: (
        Literal["missing-inputs", "unsupported-device", "input-quality", "system-error"] | None
    )

    @model_validator(mode="after")
    def result_shape(self) -> "Attempt":
        if self.abstention is not None and self.points:
            raise ValueError("Abstention contains a forecast")
        if self.abstention is None and (
            self.input_snapshot_sha256 is None
            or tuple(p.horizon_minutes for p in self.points) != HORIZONS
            or any(
                p.target_time != self.anchor + timedelta(minutes=p.horizon_minutes)
                or p.upper_mg_dl > 1000
                for p in self.points
            )
        ):
            raise ValueError("Forecast targets differ from schedule")
        if len(self.input_revisions) != len(set(self.input_revisions)):
            raise ValueError("Duplicate input revision")
        return self

    def digest(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


def sensor_snapshot_digest(rows: list[SensorRevision]) -> str:
    """Bind immutable CGM contents to the receipt, independent of reference order."""
    payload = "\n".join(row.model_dump_json() for row in sorted(rows, key=lambda row: row.id))
    return sha256(payload.encode()).hexdigest()


class Receipt(ForecastContract):
    participant: UUID
    anchor: Time
    committed_at: Time
    attempt_sha256: Digest


class AttemptLog(ForecastContract):
    study_id: UUID
    protocol_sha256: Digest
    forecasts: tuple[Attempt, ...] = Field(max_length=MAX_OPPORTUNITIES)


class ReceiptLog(ForecastContract):
    study_id: UUID
    protocol_sha256: Digest
    receipts: tuple[Receipt, ...] = Field(max_length=MAX_OPPORTUNITIES)


class Observations(ForecastContract):
    study_id: UUID
    protocol_sha256: Digest
    readings: tuple[SensorRevision, ...] = Field(max_length=1_000_000)


@dataclass
class PatientMetrics:
    attempted: int = 0
    issued: int = 0
    receipt_delays_seconds: list[float] = field(default_factory=list)
    # Per horizon, track the absolute error, baseline error, coverage and width.
    matched: dict[Horizon, list[tuple[float, float, bool, float]]] = field(
        default_factory=lambda: {horizon: [] for horizon in HORIZONS}
    )
    unavailable: Counter[str] = field(default_factory=Counter)


class Readings:
    """Resolve visible revisions by participant and sensor instant."""

    def __init__(self, evidence: Observations, groups: dict[UUID, Group]) -> None:
        self.revisions: dict[Key, list[SensorRevision]] = defaultdict(list)
        self.by_id: dict[UUID, SensorRevision] = {}
        for row in evidence.readings:
            group = groups.get(row.participant)
            if group is None or row.source != group.source or row.id in self.by_id:
                raise ValueError("Unexpected participant, source, or duplicate sensor revision")
            self.by_id[row.id] = row
            self.revisions[row.participant, row.event_time].append(row)
        for series in self.revisions.values():
            series.sort(key=lambda row: row.revision)
            if any(
                a.revision == b.revision or a.available_at > b.available_at
                for a, b in pairwise(series)
            ):
                raise ValueError("Conflicting committed sensor revision order")

    def at(self, patient: UUID, when: datetime, cutoff: datetime) -> SensorRevision | None:
        return next(
            (
                row
                for row in reversed(self.revisions.get((patient, when), ()))
                if row.available_at <= cutoff
            ),
            None,
        )

    def anchor(self, attempt: Attempt, group: Group) -> float | None:
        referenced = set(attempt.input_revisions)
        snapshot = []
        start = attempt.anchor - timedelta(hours=group.max_history_hours)
        for identity in referenced:
            row = self.by_id.get(identity)
            if (
                row is None
                or row.participant != attempt.participant
                or not start <= row.event_time <= attempt.anchor
                or row.available_at > attempt.input_cutoff
                or self.at(row.participant, row.event_time, attempt.input_cutoff) != row
                or row.observed_mg_dl() is None
            ):
                return None
            snapshot.append(row)
        if sensor_snapshot_digest(snapshot) != attempt.input_snapshot_sha256:
            return None
        for offset in range(group.history_readings):
            when = attempt.anchor - timedelta(minutes=group.cadence_minutes * offset)
            reading = self.at(attempt.participant, when, attempt.input_cutoff)
            if reading is None or reading.id not in referenced:
                return None
        anchor = self.at(attempt.participant, attempt.anchor, attempt.input_cutoff)
        return anchor.observed_mg_dl() if anchor is not None else None


def evaluate(
    protocol: Protocol,
    protocol_sha256: str,
    log: AttemptLog,
    journal: ReceiptLog,
    observations: Observations,
) -> dict[str, object]:
    if any(
        source.study_id != protocol.study_id or source.protocol_sha256 != protocol_sha256
        for source in (log, journal, observations)
    ):
        raise ValueError("Input study or protocol digest mismatch")
    groups = {group.name: group for group in protocol.groups}
    scopes = {entry.participant: groups[entry.group] for entry in protocol.enrollments}
    sensors = Readings(observations, scopes)
    forecasts = {(row.participant, row.anchor): row for row in log.forecasts}
    receipts = {(row.participant, row.anchor): row for row in journal.receipts}
    if len(forecasts) != len(log.forecasts) or len(receipts) != len(journal.receipts):
        raise ValueError("Duplicate scheduled opportunity")
    grouped: dict[str, list[PatientMetrics]] = defaultdict(list)
    for entry in protocol.enrollments:
        group = groups[entry.group]
        result = PatientMetrics(attempted=entry.attempts)
        grouped[group.name].append(result)
        for number in range(entry.attempts):
            when = entry.start + timedelta(minutes=number * entry.stride_minutes)
            attempt = forecasts.pop((entry.participant, when), None)
            receipt = receipts.pop((entry.participant, when), None)
            missing = check_attempt(protocol, group, attempt, receipt)
            if missing:
                result.unavailable[missing] += 1
                continue
            assert attempt is not None and receipt is not None
            anchor = sensors.anchor(attempt, group)
            if anchor is None:
                result.unavailable["invalid-or-unavailable-input"] += 1
                continue
            result.issued += 1
            result.receipt_delays_seconds.append((receipt.committed_at - when).total_seconds())
            for point in attempt.points:
                target = sensors.at(entry.participant, point.target_time, protocol.review_at)
                actual = target.observed_mg_dl() if target is not None else None
                if actual is not None:
                    result.matched[point.horizon_minutes].append(
                        (
                            abs(actual - point.glucose_mg_dl),
                            abs(actual - anchor),
                            point.lower_mg_dl <= actual <= point.upper_mg_dl,
                            point.upper_mg_dl - point.lower_mg_dl,
                        )
                    )
    if forecasts or receipts:
        raise ValueError("Evidence contains unscheduled opportunities")
    reports = {name: summarize(group, grouped[name]) for name, group in groups.items()}
    return {
        "format": "phase06-shadow-evidence-v1",
        "protocol_sha256": protocol_sha256,
        "model_sha256": protocol.model_sha256,
        "evidence_kind": protocol.evidence_kind,
        "aggregate_engineering_gates_met": all(report["gates_met"] for report in reports.values()),
        "clinical_use_authorized": False,
        "artifact_reproduction_verified": False,
        "canonical_visibility_verified": False,
        "groups": reports,
    }


def check_attempt(
    protocol: Protocol, group: Group, attempt: Attempt | None, receipt: Receipt | None
) -> str | None:
    if attempt is None:
        return "missing-forecast" if receipt is None else "orphan-receipt"
    if receipt is None:
        return "missing-receipt"
    deadline = attempt.anchor + timedelta(seconds=group.max_issue_delay_seconds)
    if (
        receipt.attempt_sha256 != attempt.digest()
        or attempt.model_sha256 != protocol.model_sha256
        or not attempt.anchor <= attempt.input_cutoff <= receipt.committed_at <= deadline
    ):
        return "receipt-model-or-time-mismatch"
    return f"abstained-{attempt.abstention}" if attempt.abstention is not None else None


def summarize(group: Group, patients: list[PatientMetrics]) -> dict[str, object]:
    issued = sum(row.issued for row in patients)
    attempted = sum(row.attempted for row in patients)
    fraction = mean(row.issued / row.attempted for row in patients) if patients else 0.0
    reasons: Counter[str] = Counter()
    for patient in patients:
        reasons.update(patient.unavailable)
    largest_delay = max(
        (seconds for patient in patients for seconds in patient.receipt_delays_seconds),
        default=None,
    )
    metrics: dict[int, dict[str, object]] = {}
    for horizon, width in zip(HORIZONS, group.reference_widths, strict=True):
        matched = [p.matched[horizon] for p in patients]
        scorable = [series for series in matched if series]
        values = (
            {
                "model_mae_mg_dl": mean(mean(row[0] for row in series) for series in scorable),
                "persistence_mae_mg_dl": mean(
                    mean(row[1] for row in series) for series in scorable
                ),
                "model_rmse_mg_dl": sqrt(
                    mean(mean(row[0] ** 2 for row in series) for series in scorable)
                ),
                "interval_coverage": mean(mean(row[2] for row in series) for series in scorable),
                "relative_mean_width": mean(mean(row[3] for row in series) for series in scorable)
                / width,
            }
            if scorable
            else {}
        )
        label_fraction = (
            mean(len(p.matched[horizon]) / p.issued if p.issued else 0.0 for p in patients)
            if patients
            else 0.0
        )
        participant_gate = len(matched) >= group.minimum_participants and all(
            len(series) >= group.minimum_matched_per_participant for series in matched
        )
        gates = {
            "enough_matches_per_participant": participant_gate,
            "matched_fraction": label_fraction >= group.minimum_matched_fraction,
            "mae_beats_persistence": bool(values)
            and values["model_mae_mg_dl"] < values["persistence_mae_mg_dl"],
            "interval_coverage": bool(values) and values["interval_coverage"] >= COVERAGE_GOAL,
            "interval_width": bool(values) and values["relative_mean_width"] <= MAX_WIDTH_RATIO,
        }
        metrics[horizon] = {
            **values,
            "minimum_lead_seconds_from_receipt": (
                horizon * 60 - largest_delay if largest_delay is not None else None
            ),
            "matched_rows": sum(map(len, matched)),
            "participants_with_matches": len(scorable),
            "matched_fraction": label_fraction,
            "gates": gates,
            "gates_met": all(gates.values()),
        }
    # Invalid, inconsistent or missing audit evidence cannot pass by dropping rows.
    audit_integrity = all(reason.startswith("abstained-") for reason in reasons)
    return {
        "scheduled": attempted,
        "issued": issued,
        "issued_fraction": fraction,
        "valid_audit": audit_integrity,
        "unavailable_reasons": dict(sorted(reasons.items())),
        "horizons": metrics,
        "gates_met": audit_integrity
        and fraction >= group.minimum_issued_fraction
        and all(item["gates_met"] for item in metrics.values()),
    }
