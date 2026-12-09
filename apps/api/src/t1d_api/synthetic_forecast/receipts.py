"""Scoped custody after an independently authenticated forecast export."""

from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from t1d_memory.episodes import canonical_hash

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.service import audit
from t1d_api.db.models import AuditEvent
from t1d_api.db.session import Database, Scope, authorize
from t1d_api.synthetic_forecast.contracts import ForecastContract, Profile, Time
from t1d_api.synthetic_forecast.input_manifest import Digest
from t1d_api.synthetic_forecast.persistence import (
    StoredForecast,
    _audit_record,
    _authorize,
    _lock_sources,
    load_forecast_manifest,
)

RECEIPT_WINDOW = timedelta(minutes=3)


class ReceiptAcknowledgment(ForecastContract):
    opportunity_id: UUID
    scheduled_at: Time
    export_audit_id: UUID
    observed_manifest_sha256: Digest


class ForecastReceipt(ForecastContract):
    version: Literal["synthetic-forecast-receipt-v1"] = "synthetic-forecast-receipt-v1"
    id: UUID
    study_id: UUID
    patient_id: UUID
    custodian_id: UUID
    opportunity_id: UUID
    scheduled_at: Time
    manifest_id: UUID
    manifest_sha256: Digest
    result_sha256: Digest
    artifact_sha256: Digest
    profile: Profile
    measurement_anchor: Time
    input_cutoff: Time
    capture_audit_id: UUID
    capture_audit_at: Time
    export_audit_id: UUID
    export_audit_at: Time
    committed_release_observed_at: Time
    received_at: Time
    expires_at: Time
    audit_correlation_id: UUID

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


def _export_audit(session: Session, scope: Scope, receipt: ForecastReceipt) -> AuditEvent:
    row = session.scalar(
        select(AuditEvent).where(
            AuditEvent.id == receipt.export_audit_id,
            AuditEvent.study_id == scope.study_id,
            AuditEvent.patient_id == scope.patient_id,
            AuditEvent.actor_ref == str(receipt.custodian_id),
            AuditEvent.resource_id == receipt.manifest_id,
            AuditEvent.resource_type == "forecast",
            AuditEvent.action == "forecast_evidence_export",
            AuditEvent.outcome == "recorded",
        )
    )
    if row is None:
        raise DataError(404, "FORECAST_EXPORT_RECEIPT_UNAVAILABLE")
    return row


def _verify_binding(
    session: Session, scope: Scope, stored: StoredForecast, receipt: ForecastReceipt
) -> None:
    inputs = stored.inputs
    capture = _audit_record(
        session, scope, "forecast_capture", inputs.id, inputs.audit_reference, inputs.actor_id
    )
    exported = _export_audit(session, scope, receipt)
    if (
        receipt.custodian_id == inputs.actor_id
        or (receipt.study_id, receipt.patient_id) != (scope.study_id, scope.patient_id)
        or receipt.manifest_id != inputs.id
        or receipt.manifest_sha256 != stored.digest()
        or receipt.result_sha256 != inputs.result_sha256
        or receipt.profile != inputs.model_profile
        or receipt.artifact_sha256 != inputs.artifact_sha256
        or (receipt.capture_audit_id, receipt.capture_audit_at) != (capture.id, capture.created_at)
        or receipt.export_audit_at != exported.created_at
        or receipt.expires_at != inputs.expires_at
        or receipt.measurement_anchor != inputs.readings[-1].event_time
        or receipt.input_cutoff != inputs.cutoff
        or receipt.measurement_anchor > receipt.input_cutoff
        or not (
            receipt.scheduled_at
            <= receipt.input_cutoff
            <= receipt.capture_audit_at
            <= receipt.export_audit_at
            <= receipt.committed_release_observed_at
            <= receipt.received_at
            <= receipt.scheduled_at + RECEIPT_WINDOW
        )
        or receipt.received_at
        >= min(inputs.expires_at, inputs.cutoff + timedelta(minutes=min(inputs.horizons_minutes)))
    ):
        raise DataError(422, "FORECAST_RECEIPT_BINDING_INVALID")


def read_receipt(session: Session, scope: Scope, identity: UUID) -> ForecastReceipt:
    row = session.execute(
        text(
            "SELECT manifest_id,custodian_id,expires_at,digest,payload "
            "FROM synthetic_forecast_receipts WHERE id=:id AND study_id=:study "
            "AND patient_id=:patient"
        ),
        {"id": identity, "study": scope.study_id, "patient": scope.patient_id},
    ).one_or_none()
    if row is None:
        raise DataError(404, "FORECAST_RECEIPT_UNAVAILABLE")
    receipt = ForecastReceipt.model_validate(row.payload)
    if (
        receipt.id != identity
        or (receipt.manifest_id, receipt.custodian_id, receipt.expires_at)
        != (row.manifest_id, row.custodian_id, row.expires_at)
        or receipt.digest() != row.digest
    ):
        raise DataError(503, "FORECAST_RECEIPT_INTEGRITY_FAILURE")
    stored = load_forecast_manifest(session, scope, receipt.manifest_id)
    _verify_binding(session, scope, stored, receipt)
    _audit_record(
        session,
        scope,
        "forecast_receipt",
        receipt.id,
        receipt.audit_correlation_id,
        receipt.custodian_id,
    )
    return receipt


def acknowledge_receipt(
    db: Database,
    scope: Scope,
    principal: Principal,
    manifest: UUID,
    body: ReceiptAcknowledgment,
    correlation: UUID,
) -> ForecastReceipt:
    with db.sessions.begin() as session:
        _authorize(session, scope, principal)
        authorize(session, scope, True)
        stored = load_forecast_manifest(session, scope, manifest)
        inputs = stored.inputs
        if inputs.actor_id == scope.actor_id:
            raise DataError(403, "FORECAST_RECEIPT_INDEPENDENT_CUSTODY_REQUIRED")
        if _lock_sources(session, scope, inputs) != stored.sources:
            raise DataError(503, "FORECAST_MANIFEST_INTEGRITY_FAILURE")
        capture = _audit_record(
            session, scope, "forecast_capture", manifest, inputs.audit_reference, inputs.actor_id
        )
        # This runs in a distinct request/transaction. A visible audit row proves the export
        # committed before this observation. It is an upper bound on release completion.
        exported = session.scalar(
            select(AuditEvent).where(
                AuditEvent.id == body.export_audit_id,
                AuditEvent.study_id == scope.study_id,
                AuditEvent.patient_id == scope.patient_id,
                AuditEvent.actor_ref == str(scope.actor_id),
                AuditEvent.resource_id == manifest,
                AuditEvent.resource_type == "forecast",
                AuditEvent.action == "forecast_evidence_export",
                AuditEvent.outcome == "recorded",
            )
        )
        if exported is None:
            raise DataError(404, "FORECAST_EXPORT_RECEIPT_UNAVAILABLE")
        observed, received = session.execute(
            text("SELECT statement_timestamp(), clock_timestamp()")
        ).one()
        receipt = ForecastReceipt(
            id=uuid4(),
            study_id=scope.study_id,
            patient_id=scope.patient_id,
            custodian_id=scope.actor_id,
            opportunity_id=body.opportunity_id,
            scheduled_at=body.scheduled_at,
            manifest_id=manifest,
            manifest_sha256=body.observed_manifest_sha256,
            result_sha256=inputs.result_sha256,
            artifact_sha256=inputs.artifact_sha256,
            profile=inputs.model_profile,
            measurement_anchor=inputs.readings[-1].event_time,
            input_cutoff=inputs.cutoff,
            capture_audit_id=capture.id,
            capture_audit_at=capture.created_at,
            export_audit_id=exported.id,
            export_audit_at=exported.created_at,
            committed_release_observed_at=observed,
            received_at=received,
            expires_at=inputs.expires_at,
            audit_correlation_id=correlation,
        )
        _verify_binding(session, scope, stored, receipt)
        inserted = session.execute(
            text(
                "INSERT INTO synthetic_forecast_receipts "
                "(id,study_id,patient_id,manifest_id,custodian_id,expires_at,digest,payload) "
                "VALUES (:id,:study,:patient,:manifest,:actor,:expires,:digest,"
                "CAST(:payload AS jsonb)) "
                "ON CONFLICT (manifest_id) DO NOTHING RETURNING id"
            ),
            {
                "id": receipt.id,
                "study": scope.study_id,
                "patient": scope.patient_id,
                "manifest": manifest,
                "actor": scope.actor_id,
                "expires": receipt.expires_at,
                "digest": receipt.digest(),
                "payload": receipt.model_dump_json(),
            },
        ).scalar_one_or_none()
        if inserted is None:
            raise DataError(409, "FORECAST_RECEIPT_ALREADY_RECORDED")
        audit(session, scope, "forecast_receipt", "forecast", receipt.id, correlation)
        session.flush()
        _authorize(session, scope, principal)
        if not session.execute(
            text("SELECT clock_timestamp() < :expiry"), {"expiry": receipt.expires_at}
        ).scalar_one():
            raise DataError(404, "FORECAST_RECEIPT_UNAVAILABLE")
        return receipt
