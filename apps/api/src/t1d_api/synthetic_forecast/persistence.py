"""Internal, explicitly enabled synthetic forecast capture and audited replay."""

from datetime import datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from t1d_memory.episodes import canonical_hash

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.service import audit
from t1d_api.db.models import AuditEvent, EventRevision
from t1d_api.db.session import Database, Scope
from t1d_api.memory_service import MemoryService, principal_check
from t1d_api.memory_store import canonical_events
from t1d_api.metabolic_inputs import MetabolicInputs, capture_metabolic_inputs
from t1d_api.synthetic_forecast.contracts import (
    ForecastContract,
    ForecastPoint,
    ForecastRequest,
    Profile,
)
from t1d_api.synthetic_forecast.engine import FORECAST_LOOKBACK
from t1d_api.synthetic_forecast.input_manifest import (
    ForecastInputManifest,
    prepare_manifest,
    reproduce_forecast,
)

POLICY: Final = "synthetic-forecast-retention-v1"


class ForecastSource(ForecastContract):
    kind: Literal["cgm"] = "cgm"
    revision_id: UUID
    study_id: UUID
    patient_id: UUID
    source_ref: str
    source_version: str


class StoredForecast(ForecastContract):
    inputs: ForecastInputManifest
    sources: tuple[ForecastSource, ...]

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


class ForecastEvidenceExport(ForecastContract):
    version: Literal["synthetic-forecast-evidence-export-v1"] = (
        "synthetic-forecast-evidence-export-v1"
    )
    forecast: StoredForecast
    stored_manifest_sha256: str
    capture_audit_id: UUID
    issued_at: datetime
    export_audit_id: UUID
    committed_visibility: Literal["verified-fresh-capture"] = "verified-fresh-capture"
    artifact_reproduced: Literal[True] = True
    independently_observed_outcomes: Literal["not-assessed"] = "not-assessed"
    points: tuple[ForecastPoint, ...]


def _audit_record(
    session: Session, scope: Scope, action: str, identity: UUID, correlation: UUID, actor: UUID
) -> AuditEvent:
    records = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.study_id == scope.study_id,
            AuditEvent.patient_id == scope.patient_id,
            AuditEvent.actor_ref == str(actor),
            AuditEvent.action == action,
            AuditEvent.resource_type == "forecast",
            AuditEvent.resource_id == identity,
            AuditEvent.outcome == "recorded",
            AuditEvent.correlation_id == correlation,
        )
        .limit(2)
    ).all()
    if len(records) != 1:
        raise DataError(503, "FORECAST_AUDIT_EVIDENCE_UNAVAILABLE")
    return records[0]


def _authorize(session: Session, scope: Scope, principal: Principal) -> None:
    principal_check(scope, principal)
    MemoryService.authorize_synthetic(session, scope)


def _lock_sources(
    session: Session, scope: Scope, inputs: ForecastInputManifest
) -> tuple[ForecastSource, ...]:
    ids = [reading.id for reading in inputs.readings]
    if not session.execute(
        text("SELECT public.t1d_lock_forecast_sources(:study,:patient,CAST(:ids AS uuid[]))"),
        {"study": scope.study_id, "patient": scope.patient_id, "ids": ids},
    ).scalar_one():
        raise DataError(404, "FORECAST_SOURCE_UNAVAILABLE")
    rows = session.scalars(
        select(EventRevision)
        .where(
            EventRevision.study_id == scope.study_id,
            EventRevision.patient_id == scope.patient_id,
            EventRevision.kind == "cgm",
            EventRevision.id.in_(ids),
        )
        .order_by(EventRevision.id)
    )
    return tuple(
        ForecastSource(
            revision_id=row.id,
            study_id=row.study_id,
            patient_id=row.patient_id,
            source_ref=row.source_ref,
            source_version=row.source_version,
        )
        for row in rows
    )


def _finish_release(
    session: Session,
    scope: Scope,
    principal: Principal,
    inputs: ForecastInputManifest,
    action: str,
    correlation: UUID,
) -> None:
    audit(session, scope, action, "forecast", inputs.id, correlation)
    session.flush()
    principal_check(scope, principal)
    if not session.execute(
        text("SELECT clock_timestamp() < :expiry"), {"expiry": inputs.expires_at}
    ).scalar_one():
        raise DataError(404, "FORECAST_MANIFEST_UNAVAILABLE")


def load_forecast_manifest(session: Session, scope: Scope, identity: UUID) -> StoredForecast:
    row = (
        session.execute(
            text(
                "SELECT captured_at,expires_at,digest,manifest FROM forecast_manifests "
                "WHERE id=:id AND study_id=:study AND patient_id=:patient "
                "AND expires_at>clock_timestamp()"
            ),
            {"id": identity, "study": scope.study_id, "patient": scope.patient_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise DataError(404, "FORECAST_MANIFEST_UNAVAILABLE")
    stored = StoredForecast.model_validate(row["manifest"])
    inputs = stored.inputs
    if (
        stored.digest() != row["digest"]
        or (inputs.id, inputs.study_id, inputs.patient_id)
        != (identity, scope.study_id, scope.patient_id)
        or inputs.retention_policy_ref != POLICY
        or inputs.cutoff != row["captured_at"]
        or inputs.expires_at != row["expires_at"]
    ):
        raise DataError(503, "FORECAST_MANIFEST_INTEGRITY_FAILURE")
    return stored


class ForecastPersistence:
    def __init__(self, database: Database, *, enable_synthetic: bool = False) -> None:
        self.database = database
        self.enabled = enable_synthetic

    def _gate(self) -> None:
        if not self.enabled:
            raise DataError(404, "FORECAST_UNAVAILABLE")

    def authorize(self, scope: Scope, principal: Principal) -> None:
        self._gate()
        with self.database.sessions.begin() as session:
            _authorize(session, scope, principal)

    def release_abstention(self, scope: Scope, principal: Principal, correlation: UUID) -> None:
        self._gate()
        with self.database.sessions.begin() as session:
            _authorize(session, scope, principal)
            audit(session, scope, "forecast_abstention", "forecast", None, correlation)
            session.flush()
            principal_check(scope, principal)

    def capture(
        self,
        scope: Scope,
        principal: Principal,
        correlation: UUID,
        *,
        profile: Profile = "persistence-v1",
    ) -> tuple[UUID, list[ForecastPoint]]:
        captured = self._capture_profiles(scope, principal, correlation, (profile,))
        return captured[0]

    def capture_pair(
        self, scope: Scope, principal: Principal, correlation: UUID, profile: Profile
    ) -> tuple[UUID, UUID]:
        if profile == "persistence-v1":
            raise DataError(422, "FORECAST_PAIR_PROFILE_REQUIRED")
        baseline, candidate = self._capture_profiles(
            scope, principal, correlation, ("persistence-v1", profile)
        )
        return baseline[0], candidate[0]

    def _capture_profiles(
        self, scope: Scope, principal: Principal, correlation: UUID, profiles: tuple[Profile, ...]
    ) -> list[tuple[UUID, list[ForecastPoint]]]:
        self.authorize(scope, principal)
        candidate = capture_metabolic_inputs(
            self.database, scope, kinds=("cgm",), lookback=FORECAST_LOOKBACK
        )
        manifests = [
            prepare_manifest(
                scope,
                candidate,
                ForecastRequest(input_cutoff=candidate.cutoff, model_profile=profile),
                retention_policy_ref=POLICY,
                retention=timedelta(hours=24),
                audit_reference=correlation,
            )
            for profile in profiles
        ]
        forecasts = [
            (inputs.id, reproduce_forecast(inputs, inputs.digest())) for inputs in manifests
        ]
        inputs = manifests[0]
        with self.database.sessions.begin() as session:
            _authorize(session, scope, principal)
            sources = _lock_sources(session, scope, inputs)
            if (
                session.scalar(
                    select(EventRevision.id)
                    .where(
                        EventRevision.supersedes_id.in_([source.revision_id for source in sources])
                    )
                    .limit(1)
                )
                is not None
            ):
                raise DataError(409, "FORECAST_CAPTURE_CHANGED")
            events = canonical_events(
                session,
                scope,
                candidate.cutoff,
                include_quarantined=True,
                kinds=("cgm",),
                event_start=candidate.cutoff - FORECAST_LOOKBACK,
            )
            if (
                MetabolicInputs(candidate.cutoff, tuple(events)).digest()
                != inputs.canonical_inputs_sha256
            ):
                raise DataError(409, "FORECAST_CAPTURE_CHANGED")
            if not session.execute(
                text("SELECT clock_timestamp() < :expiry"), {"expiry": inputs.expires_at}
            ).scalar_one():
                raise DataError(404, "FORECAST_MANIFEST_UNAVAILABLE")
            for inputs in manifests:
                stored = StoredForecast(inputs=inputs, sources=sources)
                session.execute(
                    text(
                        "INSERT INTO forecast_manifests "
                        "(id,study_id,patient_id,captured_at,expires_at,digest,manifest) VALUES "
                        "(:id,:study,:patient,:cutoff,:expiry,:digest,CAST(:manifest AS jsonb))"
                    ),
                    {
                        "id": inputs.id,
                        "study": scope.study_id,
                        "patient": scope.patient_id,
                        "cutoff": inputs.cutoff,
                        "expiry": inputs.expires_at,
                        "digest": stored.digest(),
                        "manifest": stored.model_dump_json(),
                    },
                )
                _finish_release(session, scope, principal, inputs, "forecast_capture", correlation)
        return forecasts

    def replay(
        self, scope: Scope, principal: Principal, identity: UUID, correlation: UUID
    ) -> list[ForecastPoint]:
        return self._release(scope, principal, identity, correlation, "forecast_replay")[0]

    def export_evidence(
        self, scope: Scope, principal: Principal, identity: UUID, correlation: UUID
    ) -> ForecastEvidenceExport:
        _, exported = self._release(
            scope, principal, identity, correlation, "forecast_evidence_export"
        )
        assert exported is not None
        return exported

    def _release(
        self,
        scope: Scope,
        principal: Principal,
        identity: UUID,
        correlation: UUID,
        action: Literal["forecast_replay", "forecast_evidence_export"],
    ) -> tuple[list[ForecastPoint], ForecastEvidenceExport | None]:
        self._gate()
        with self.database.sessions.begin() as session:
            _authorize(session, scope, principal)
            stored = load_forecast_manifest(session, scope, identity)
        points = reproduce_forecast(stored.inputs, stored.inputs.digest())
        with self.database.sessions.begin() as session:
            _authorize(session, scope, principal)
            sources = _lock_sources(session, scope, stored.inputs)
            if (
                load_forecast_manifest(session, scope, identity) != stored
                or sources != stored.sources
            ):
                raise DataError(503, "FORECAST_MANIFEST_INTEGRITY_FAILURE")
            exported = None
            if action == "forecast_evidence_export":
                capture = _audit_record(
                    session,
                    scope,
                    "forecast_capture",
                    identity,
                    stored.inputs.audit_reference,
                    stored.inputs.actor_id,
                )
                if not stored.inputs.cutoff <= capture.created_at < stored.inputs.expires_at:
                    raise DataError(503, "FORECAST_AUDIT_EVIDENCE_UNAVAILABLE")
            _finish_release(session, scope, principal, stored.inputs, action, correlation)
            if action == "forecast_evidence_export":
                released = _audit_record(
                    session, scope, action, identity, correlation, scope.actor_id
                )
                exported = ForecastEvidenceExport(
                    forecast=stored,
                    stored_manifest_sha256=stored.digest(),
                    capture_audit_id=capture.id,
                    issued_at=capture.created_at,
                    export_audit_id=released.id,
                    points=tuple(points),
                )
        return points, exported
