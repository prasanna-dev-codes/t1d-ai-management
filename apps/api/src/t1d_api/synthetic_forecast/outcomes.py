"""Versioned single-patient online synthetic evaluation of one frozen forecast pair."""

from datetime import datetime, timedelta
from math import sqrt
from statistics import mean
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from t1d_memory.episodes import canonical_hash

from t1d_api.data.errors import DataError
from t1d_api.db.models import CGMReading, EventRevision
from t1d_api.db.session import Scope
from t1d_api.memory_snapshots import committed_cutoff
from t1d_api.memory_store import canonical_events
from t1d_api.synthetic_forecast.canonical import canonical_reading
from t1d_api.synthetic_forecast.contracts import (
    HORIZONS,
    Finite,
    ForecastContract,
    ForecastPoint,
    Horizon,
    Time,
)
from t1d_api.synthetic_forecast.engine import Abstain
from t1d_api.synthetic_forecast.input_manifest import Digest, reproduce_forecast
from t1d_api.synthetic_forecast.persistence import StoredForecast, load_forecast_manifest
from t1d_api.synthetic_forecast.receipts import ForecastReceipt, read_receipt

MATCH_WINDOW = timedelta(seconds=150)


class OutcomeEvaluationRequest(ForecastContract):
    protocol: Literal["online-synthetic-paired-outcome-v1"]
    baseline_receipt: UUID
    candidate_receipt: UUID
    expected_revision: int


class OutcomeObservation(ForecastContract):
    revision_id: UUID
    predecessor_id: UUID | None
    revision: int
    source_ref: str
    source_version: str
    measured_at: Time
    recorded_at: Time
    available_at: Time
    original_unit: Literal["mg/dL", "mmol/L"]
    normalized_unit: Literal["mg/dL"] = "mg/dL"
    normalized_value: Finite
    quality: Literal["accepted", "warning"]


class OutcomeSlot(ForecastContract):
    horizon_minutes: Horizon
    target_at: Time
    effective_lead_seconds: Finite
    outcome: OutcomeObservation | None
    reason: Literal["missing", "ineligible", "ambiguous"] | None


class PairMetrics(ForecastContract):
    mae_mg_dl: Finite
    rmse_mg_dl: Finite
    bias_mg_dl: Finite
    interval_coverage: Finite
    mean_interval_width_mg_dl: Finite


class OutcomeEvaluation(ForecastContract):
    protocol: Literal["online-synthetic-paired-outcome-v1"] = "online-synthetic-paired-outcome-v1"
    implementation: Literal["synthetic-pair-metrics-v1"] = "synthetic-pair-metrics-v1"
    evidence_mode: Literal["online-disposable-synthetic"] = "online-disposable-synthetic"
    id: UUID
    candidate_id: UUID
    study_id: UUID
    patient_id: UUID
    evaluator: UUID
    opportunity_id: UUID
    baseline_receipt: UUID
    baseline_receipt_digest: Digest
    candidate_receipt: UUID
    candidate_receipt_digest: Digest
    baseline_manifest: UUID
    baseline_manifest_sha256: Digest
    candidate_manifest: UUID
    candidate_manifest_sha256: Digest
    outcome_cutoff: Time
    reviewed_at: Time
    expires_at: Time
    matched: int
    missing: int
    baseline: PairMetrics | None
    candidate: PairMetrics | None
    status: Literal["criteria_satisfied", "criteria_not_satisfied"]
    reason_codes: tuple[str, ...]
    slots: tuple[OutcomeSlot, ...]
    audit_correlation_id: UUID

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


def score_pair(
    baseline: list[ForecastPoint],
    candidate: list[ForecastPoint],
    slots: tuple[OutcomeSlot, ...],
) -> tuple[PairMetrics | None, PairMetrics | None, tuple[str, ...]]:
    """Use the same signed residual, interval and persistence comparisons as offline scoring."""
    if not (
        tuple(point.horizon_minutes for point in baseline)
        == tuple(point.horizon_minutes for point in candidate)
        == tuple(slot.horizon_minutes for slot in slots)
        == HORIZONS
    ) or any(
        slot.target_at != base.target_time or slot.target_at != proposed.target_time
        for base, proposed, slot in zip(baseline, candidate, slots, strict=True)
    ):
        raise ValueError("Forecast horizons or target times are inconsistent")

    def score(points: list[ForecastPoint]) -> PairMetrics | None:
        matched = [
            (point, slot.outcome.normalized_value)
            for point, slot in zip(points, slots, strict=True)
            if slot.outcome is not None
        ]
        if not matched:
            return None
        residuals = [point.glucose_mg_dl - actual for point, actual in matched]
        return PairMetrics(
            mae_mg_dl=mean(abs(error) for error in residuals),
            rmse_mg_dl=sqrt(mean(error**2 for error in residuals)),
            bias_mg_dl=mean(residuals),
            interval_coverage=mean(
                point.lower_mg_dl <= actual <= point.upper_mg_dl for point, actual in matched
            ),
            mean_interval_width_mg_dl=mean(
                point.upper_mg_dl - point.lower_mg_dl for point, _ in matched
            ),
        )

    base, proposed = score(baseline), score(candidate)
    reasons = []
    # Four paired matches are an engineering criterion for one opportunity.
    # The separate multi-participant prospective qualification retains its own thresholds.
    if any(slot.outcome is None for slot in slots):
        reasons.append("OUTCOME_MATCHES_INCOMPLETE")
    if base and proposed:
        if proposed.mae_mg_dl >= base.mae_mg_dl:
            reasons.append("CANDIDATE_DOES_NOT_BEAT_BASELINE")
        if proposed.interval_coverage < 0.90:
            reasons.append("CANDIDATE_INTERVAL_COVERAGE_INSUFFICIENT")
    return base, proposed, tuple(reasons)


def _pair(
    scope: Scope,
    baseline: StoredForecast,
    candidate: StoredForecast,
    left: ForecastReceipt,
    right: ForecastReceipt,
) -> datetime:
    if (
        left.manifest_id != baseline.inputs.id
        or right.manifest_id != candidate.inputs.id
        or left.opportunity_id != right.opportunity_id
        or left.scheduled_at != right.scheduled_at
        or left.custodian_id != right.custodian_id
        or baseline.inputs.cutoff != candidate.inputs.cutoff
        or baseline.inputs.canonical_inputs_sha256 != candidate.inputs.canonical_inputs_sha256
        or baseline.sources != candidate.sources
        or baseline.inputs.actor_id != candidate.inputs.actor_id
        or baseline.inputs.artifact_sha256 != candidate.inputs.artifact_sha256
        or baseline.inputs.horizons_minutes != HORIZONS
        or candidate.inputs.horizons_minutes != HORIZONS
        or baseline.inputs.model_profile != "persistence-v1"
        or candidate.inputs.model_profile == "persistence-v1"
    ):
        raise DataError(422, "OUTCOME_FORECAST_PAIR_MISMATCH")
    if scope.actor_id in {left.custodian_id, baseline.inputs.actor_id}:
        raise DataError(403, "OUTCOME_INDEPENDENT_EVALUATOR_REQUIRED")
    return max(left.received_at, right.received_at)


def evaluate_pair(
    session: Session,
    scope: Scope,
    identity: UUID,
    baseline: StoredForecast,
    candidate: StoredForecast,
    body: OutcomeEvaluationRequest,
    correlation: UUID,
    cutoff: datetime,
) -> OutcomeEvaluation:
    left = read_receipt(session, scope, body.baseline_receipt)
    right = read_receipt(session, scope, body.candidate_receipt)
    received = _pair(scope, baseline, candidate, left, right)
    base_points = reproduce_forecast(baseline.inputs, baseline.inputs.digest())
    candidate_points = reproduce_forecast(candidate.inputs, candidate.inputs.digest())
    if cutoff < base_points[-1].target_time + MATCH_WINDOW:
        raise DataError(409, "OUTCOME_REVIEW_WINDOW_OPEN")

    pinned_ids = {row.revision_id for row in baseline.sources}
    input_streams = set(
        session.execute(
            select(
                EventRevision.source_ref, EventRevision.source_version, EventRevision.stream_ref
            ).where(
                EventRevision.study_id == scope.study_id,
                EventRevision.patient_id == scope.patient_id,
                EventRevision.id.in_(pinned_ids),
            )
        ).tuples()
    )
    if len(input_streams) != 1:
        raise DataError(422, "OUTCOME_STREAM_UNAVAILABLE")
    stream = next(iter(input_streams))
    events = canonical_events(
        session,
        scope,
        cutoff,
        include_quarantined=True,
        kinds=("cgm",),
        event_start=base_points[0].target_time - MATCH_WINDOW,
        event_end=base_points[-1].target_time + MATCH_WINDOW,
    )
    slots = []
    # Use capture/view membership before checking eligibility; never choose based on prediction.
    for point in base_points:
        contenders = [
            event
            for event in events
            if abs(event.event_time - point.target_time) <= MATCH_WINDOW
            and received < event.event_time <= event.available_at <= cutoff
            and event.id not in pinned_ids
        ]
        contenders.sort(key=lambda event: abs(event.event_time - point.target_time))
        observed = None
        reason: Literal["missing", "ineligible", "ambiguous"] | None = "missing"
        if contenders:
            nearest = contenders[0]
            distance = abs(nearest.event_time - point.target_time)
            # Duplicate or equally near measurements are ambiguous regardless of their values.
            if (
                len(contenders) > 1
                and abs(contenders[1].event_time - point.target_time) == distance
            ):
                reason = "ambiguous"
            else:
                reason = "ineligible"
                row = session.scalar(
                    select(EventRevision).where(
                        EventRevision.id == nearest.id,
                        EventRevision.study_id == scope.study_id,
                        EventRevision.patient_id == scope.patient_id,
                    )
                )
                try:
                    reading = canonical_reading(nearest)
                except Abstain:
                    reading = None
                if (
                    row is not None
                    and reading is not None
                    and reading.valid_sensor
                    and reading.value is not None
                    and reading.quality != "quarantined"
                    and (
                        (reading.quality == "accepted" and not reading.quality_flags)
                        or (
                            reading.quality == "warning"
                            and bool(reading.quality_flags)
                            and set(reading.quality_flags)
                            <= {"SOURCE_RECORDED_AFTER_EVENT", "INGESTED_AFTER_SOURCE_RECORDING"}
                        )
                    )
                    and (row.source_ref, row.source_version, row.stream_ref) == stream
                ):
                    observed = OutcomeObservation(
                        revision_id=row.id,
                        predecessor_id=row.supersedes_id,
                        revision=row.revision,
                        source_ref=row.source_ref,
                        source_version=row.source_version,
                        measured_at=row.event_time,
                        recorded_at=row.recorded_at,
                        available_at=row.available_at,
                        original_unit=reading.unit,
                        normalized_value=reading.value
                        if reading.unit == "mg/dL"
                        else reading.value / 0.0555,
                        quality=reading.quality,
                    )
                    reason = None
        slots.append(
            OutcomeSlot(
                horizon_minutes=point.horizon_minutes,
                target_at=point.target_time,
                effective_lead_seconds=(point.target_time - received).total_seconds(),
                outcome=observed,
                reason=reason,
            )
        )
    frozen = tuple(slots)
    base, proposed, reasons = score_pair(base_points, candidate_points, frozen)
    count = sum(slot.outcome is not None for slot in frozen)
    return OutcomeEvaluation(
        id=uuid4(),
        candidate_id=identity,
        study_id=scope.study_id,
        patient_id=scope.patient_id,
        evaluator=scope.actor_id,
        opportunity_id=left.opportunity_id,
        baseline_receipt=left.id,
        baseline_receipt_digest=left.digest(),
        candidate_receipt=right.id,
        candidate_receipt_digest=right.digest(),
        baseline_manifest=baseline.inputs.id,
        baseline_manifest_sha256=baseline.digest(),
        candidate_manifest=candidate.inputs.id,
        candidate_manifest_sha256=candidate.digest(),
        outcome_cutoff=cutoff,
        reviewed_at=committed_cutoff(session),
        expires_at=min(left.expires_at, right.expires_at),
        matched=count,
        missing=len(frozen) - count,
        baseline=base,
        candidate=proposed,
        status="criteria_not_satisfied" if reasons else "criteria_satisfied",
        reason_codes=reasons,
        slots=frozen,
        audit_correlation_id=correlation,
    )


def verify_evaluation(
    session: Session,
    scope: Scope,
    identity: UUID,
    report: OutcomeEvaluation,
    digest: str,
) -> None:
    if (
        report.digest() != digest
        or (report.candidate_id, report.study_id, report.patient_id)
        != (identity, scope.study_id, scope.patient_id)
        or not report.outcome_cutoff <= report.reviewed_at < report.expires_at
        or committed_cutoff(session) >= report.expires_at
    ):
        raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
    received = []
    manifests = []
    for receipt_id, receipt_digest, manifest_id, manifest_digest in (
        (
            report.baseline_receipt,
            report.baseline_receipt_digest,
            report.baseline_manifest,
            report.baseline_manifest_sha256,
        ),
        (
            report.candidate_receipt,
            report.candidate_receipt_digest,
            report.candidate_manifest,
            report.candidate_manifest_sha256,
        ),
    ):
        receipt = read_receipt(session, scope, receipt_id)
        stored = load_forecast_manifest(session, scope, manifest_id)
        if (
            receipt.digest() != receipt_digest
            or receipt.manifest_id != manifest_id
            or stored.digest() != manifest_digest
            or report.evaluator in {receipt.custodian_id, stored.inputs.actor_id}
        ):
            raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
        received.append(receipt.received_at)
        manifests.append(stored)
    for slot in report.slots:
        outcome = slot.outcome
        if slot.effective_lead_seconds != (slot.target_at - max(received)).total_seconds() or (
            outcome is None
        ) != (slot.reason is not None):
            raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
        if outcome is None:
            continue
        record = session.execute(
            select(EventRevision, CGMReading)
            .join(
                CGMReading,
                (CGMReading.id == EventRevision.id)
                & (CGMReading.event_time == EventRevision.event_time),
            )
            .where(
                EventRevision.study_id == scope.study_id,
                EventRevision.patient_id == scope.patient_id,
                EventRevision.id == outcome.revision_id,
            )
        ).one_or_none()
        if record is None:
            raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
        row, sample = record
        if (
            sample.glucose_value is None
            or sample.sensor_status != "valid"
            or (
                row.supersedes_id,
                row.revision,
                row.source_ref,
                row.source_version,
                row.event_time,
                row.recorded_at,
                row.available_at,
                row.quality_state,
                sample.glucose_unit,
            )
            != (
                outcome.predecessor_id,
                outcome.revision,
                outcome.source_ref,
                outcome.source_version,
                outcome.measured_at,
                outcome.recorded_at,
                outcome.available_at,
                outcome.quality,
                outcome.original_unit,
            )
            or outcome.normalized_value
            != (
                float(sample.glucose_value)
                if sample.glucose_unit == "mg/dL"
                else float(sample.glucose_value) / 0.0555
            )
            or not max(received)
            < outcome.measured_at
            <= outcome.available_at
            <= report.outcome_cutoff
            or abs(outcome.measured_at - slot.target_at) > MATCH_WINDOW
            or any(
                outcome.revision_id in {bound.revision_id for bound in stored.sources}
                for stored in manifests
            )
        ):
            raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
    baseline, candidate = (
        reproduce_forecast(stored.inputs, stored.inputs.digest()) for stored in manifests
    )
    base, proposed, reasons = score_pair(baseline, candidate, report.slots)
    matched = sum(slot.outcome is not None for slot in report.slots)
    if (
        (base, proposed, reasons) != (report.baseline, report.candidate, report.reason_codes)
        or (report.matched, report.missing) != (matched, len(report.slots) - matched)
        or report.status != ("criteria_not_satisfied" if reasons else "criteria_satisfied")
    ):
        raise DataError(409, "OUTCOME_EVALUATION_UNAVAILABLE")
