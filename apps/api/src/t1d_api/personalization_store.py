"""Scoped append-only synthetic model review. This journal never selects a serving model."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.service import audit
from t1d_api.db.session import Database, Scope, authorize
from t1d_api.memory_release import lock_memory_evidence
from t1d_api.memory_service import MemoryService, principal_check
from t1d_api.memory_snapshots import verify_sources
from t1d_api.personalization_lifecycle import State
from t1d_api.synthetic_forecast.contracts import ForecastContract, Profile
from t1d_api.synthetic_forecast.input_manifest import reproduce_forecast
from t1d_api.synthetic_forecast.persistence import (
    ForecastSource,
    StoredForecast,
    load_forecast_manifest,
)

Action = Literal["evaluate", "approve", "reject", "activate", "monitor", "rollback", "retire"]


class EvidenceWindow(ForecastContract):
    manifest_id: UUID
    source_revisions: tuple[UUID, ...]
    sources: tuple[ForecastSource, ...]
    from_time: datetime
    through_time: datetime
    artifact_sha256: str
    profile: Profile
    result_sha256: str
    metric_status: Literal["observed_outcomes_unavailable"] = "observed_outcomes_unavailable"
    manifest_sha256: str


class CandidateRegistration(ForecastContract):
    baseline_manifest: UUID
    candidate_manifest: UUID


class CandidateTransition(ForecastContract):
    expected_revision: int
    action: Action
    manifest_id: UUID | None = None
    rollback_reason: Literal["review_withdrawn", "fixture_retired", "monitoring_concern"] | None = (
        None
    )


class CandidateState(ForecastContract):
    version: Literal["synthetic-personalization-journal-v1"] = (
        "synthetic-personalization-journal-v1"
    )
    identity: UUID
    study_id: UUID
    patient_id: UUID
    submitter: UUID
    state: State
    baseline: EvidenceWindow
    candidate: EvidenceWindow
    feature_version: Literal["cgm12-five-minute-age-aware-v1"] = "cgm12-five-minute-age-aware-v1"
    preprocessing_version: Literal["synthetic-research-grid5-fresh5-v2"] = (
        "synthetic-research-grid5-fresh5-v2"
    )
    preparation_protocol: Literal["prebuilt-synthetic-profiles-v1"] = (
        "prebuilt-synthetic-profiles-v1"
    )
    evaluation_protocol: Literal["held-out-synthetic-reproduction-v1"] = (
        "held-out-synthetic-reproduction-v1"
    )
    evaluation: EvidenceWindow | None = None
    readiness: Literal["independent_clinical_qualification_unavailable"] = (
        "independent_clinical_qualification_unavailable"
    )
    evaluator: UUID | None = None
    reviewer: UUID | None = None
    monitors: tuple[EvidenceWindow, ...] = ()
    rollback_reason: Literal["review_withdrawn", "fixture_retired", "monitoring_concern"] | None = (
        None
    )


class CandidateRevision(ForecastContract):
    revision: int
    recorded_at: datetime
    actor_id: UUID
    audit_id: UUID
    candidate: CandidateState


class CandidateHistory(ForecastContract):
    revisions: list[CandidateRevision]


def _window(stored: StoredForecast) -> EvidenceWindow:
    inputs = stored.inputs
    return EvidenceWindow(
        manifest_id=inputs.id,
        source_revisions=tuple(row.id for row in inputs.readings),
        sources=stored.sources,
        from_time=inputs.readings[0].event_time,
        through_time=inputs.readings[-1].event_time,
        artifact_sha256=inputs.artifact_sha256,
        profile=inputs.model_profile,
        result_sha256=inputs.result_sha256,
        manifest_sha256=stored.digest(),
    )


def _scope(session: Session, scope: Scope, principal: Principal, *, write: bool) -> None:
    principal_check(scope, principal)
    MemoryService.authorize_synthetic(session, scope)
    if write:
        authorize(session, scope, True)


def _verify(session: Session, scope: Scope, windows: tuple[EvidenceWindow, ...]) -> None:
    ids = sorted({identity for window in windows for identity in window.source_revisions})
    lock_memory_evidence(session, scope, ids, fresh=False)
    verify_sources(session, scope, ids, fresh=False)
    source_rows = session.execute(
        text(
            "SELECT id,source_ref,source_version FROM event_revisions "
            "WHERE study_id=:study AND patient_id=:patient AND kind='cgm' "
            "AND id=ANY(CAST(:ids AS uuid[]))"
        ),
        {"study": scope.study_id, "patient": scope.patient_id, "ids": ids},
    )
    actual = {identity: (ref, version) for identity, ref, version in source_rows}
    for window in windows:
        if (
            {row.revision_id for row in window.sources} != set(window.source_revisions)
            or len(window.sources) != len(window.source_revisions)
            or any(
                (row.study_id, row.patient_id) != (scope.study_id, scope.patient_id)
                or actual.get(row.revision_id) != (row.source_ref, row.source_version)
                for row in window.sources
            )
        ):
            raise DataError(409, "PERSONALIZATION_EVIDENCE_MISMATCH")
        # The forecast store validates scope, payload integrity and database-clock expiry.
        stored = load_forecast_manifest(session, scope, window.manifest_id)
        if (
            _window(stored) != window
            or not session.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM audit_events WHERE study_id=:study "
                    "AND patient_id=:patient AND action='forecast_capture' AND outcome='recorded' "
                    "AND resource_id=:manifest AND actor_ref=:actor AND correlation_id=:audit)"
                ),
                {
                    "study": scope.study_id,
                    "patient": scope.patient_id,
                    "manifest": stored.inputs.id,
                    "actor": str(stored.inputs.actor_id),
                    "audit": stored.inputs.audit_reference,
                },
            ).scalar_one()
        ):
            raise DataError(409, "PERSONALIZATION_EVIDENCE_MISMATCH")


def _append(
    session: Session, scope: Scope, state: CandidateState, revision: int, correlation: UUID
) -> CandidateRevision:
    when = session.execute(
        text(
            "INSERT INTO personalization_journal "
            "(candidate_id,revision,study_id,patient_id,actor_id,audit_id,payload) "
            "VALUES (:id,:revision,:study,:patient,:actor,:audit,CAST(:payload AS jsonb)) "
            "RETURNING recorded_at"
        ),
        {
            "id": state.identity,
            "revision": revision,
            "study": scope.study_id,
            "patient": scope.patient_id,
            "actor": scope.actor_id,
            "audit": correlation,
            "payload": state.model_dump_json(),
        },
    ).scalar_one()
    audit(
        session,
        scope,
        "personalization_revision",
        "candidate",
        state.identity,
        correlation,
        revision,
    )
    return CandidateRevision(
        revision=revision,
        recorded_at=when,
        actor_id=scope.actor_id,
        audit_id=correlation,
        candidate=state,
    )


def _history(session: Session, scope: Scope, identity: UUID) -> list[CandidateRevision]:
    rows = session.execute(
        text(
            "SELECT revision,recorded_at,actor_id,audit_id,payload FROM personalization_journal "
            "WHERE candidate_id=:id AND study_id=:study AND patient_id=:patient ORDER BY revision"
        ),
        {"id": identity, "study": scope.study_id, "patient": scope.patient_id},
    ).mappings()
    result = [
        CandidateRevision.model_validate(
            {**{k: v for k, v in row.items() if k != "payload"}, "candidate": row["payload"]}
        )
        for row in rows
    ]
    if not result:
        raise DataError(404, "PERSONALIZATION_UNAVAILABLE")
    return result


def _windows(state: CandidateState) -> tuple[EvidenceWindow, ...]:
    evaluation = () if state.evaluation is None else (state.evaluation,)
    return (state.baseline, state.candidate, *evaluation, *state.monitors)


class PersonalizationJournal:
    def __init__(self, database: Database) -> None:
        self.database = database

    def register(
        self, scope: Scope, principal: Principal, body: CandidateRegistration, correlation: UUID
    ) -> CandidateRevision:
        with self.database.sessions.begin() as session:
            _scope(session, scope, principal, write=True)
            baseline = load_forecast_manifest(session, scope, body.baseline_manifest)
            candidate = load_forecast_manifest(session, scope, body.candidate_manifest)
            base, proposed = _window(baseline), _window(candidate)
            if (
                base.profile != "persistence-v1"
                or proposed.profile == base.profile
                or base.source_revisions != proposed.source_revisions
                or base.artifact_sha256 != proposed.artifact_sha256
            ):
                raise DataError(422, "PERSONALIZATION_BASELINE_MISMATCH")
            reproduce_forecast(baseline.inputs, baseline.inputs.digest())
            reproduce_forecast(candidate.inputs, candidate.inputs.digest())
            state = CandidateState(
                identity=uuid4(),
                study_id=scope.study_id,
                patient_id=scope.patient_id,
                submitter=scope.actor_id,
                state="registered",
                baseline=base,
                candidate=proposed,
            )
            _verify(session, scope, _windows(state))
            return _append(session, scope, state, 1, correlation)

    def history(
        self, scope: Scope, principal: Principal, identity: UUID, correlation: UUID
    ) -> list[CandidateRevision]:
        with self.database.sessions.begin() as session:
            _scope(session, scope, principal, write=False)
            revisions = _history(session, scope, identity)
            _verify(session, scope, _windows(revisions[-1].candidate))
            audit(session, scope, "personalization_history", "candidate", identity, correlation)
            return revisions

    def advance(
        self,
        scope: Scope,
        principal: Principal,
        identity: UUID,
        body: CandidateTransition,
        correlation: UUID,
    ) -> CandidateRevision:
        with self.database.sessions.begin() as session:
            _scope(session, scope, principal, write=True)
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": f"personalization:{scope.study_id}:{scope.patient_id}:{identity}"},
            )
            current = _history(session, scope, identity)[-1]
            if current.revision != body.expected_revision or current.revision >= 64:
                raise DataError(409, "PERSONALIZATION_REVISION_CONFLICT")
            state = self._transition(session, scope, current.candidate, body)
            _verify(session, scope, _windows(state))
            principal_check(scope, principal)
            return _append(session, scope, state, current.revision + 1, correlation)

    @staticmethod
    def _transition(
        session: Session, scope: Scope, state: CandidateState, body: CandidateTransition
    ) -> CandidateState:
        action = body.action
        updates: dict[str, object]
        if (body.manifest_id is not None) != (action in {"evaluate", "monitor"}) or (
            body.rollback_reason is not None
        ) != (action == "rollback"):
            raise DataError(422, "PERSONALIZATION_INVALID_TRANSITION")
        if action in {"evaluate", "monitor"} and body.manifest_id is not None:
            required = "registered" if action == "evaluate" else "active"
            if state.state != required:
                raise DataError(409, "PERSONALIZATION_TRANSITION_UNAVAILABLE")
            stored = load_forecast_manifest(session, scope, body.manifest_id)
            window = _window(stored)
            if (
                stored.inputs.actor_id != scope.actor_id
                or (action == "evaluate" and scope.actor_id == state.submitter)
                or window.profile != state.candidate.profile
                or window.artifact_sha256 != state.candidate.artifact_sha256
                or any(window.from_time <= prior.through_time for prior in _windows(state))
            ):
                raise DataError(422, "PERSONALIZATION_EVIDENCE_MISMATCH")
            reproduce_forecast(stored.inputs, stored.inputs.digest())
            updates = (
                {"state": "evaluated", "evaluation": window, "evaluator": scope.actor_id}
                if action == "evaluate"
                else {"monitors": (*state.monitors, window)}
            )
        elif action in {"approve", "reject"} and state.state == "evaluated":
            if scope.actor_id in {state.submitter, state.evaluator}:
                raise DataError(403, "PERSONALIZATION_INDEPENDENT_REVIEW_REQUIRED")
            updates = {
                "state": "approved" if action == "approve" else "rejected",
                "reviewer": scope.actor_id,
            }
        elif (
            action == "activate" and state.state == "approved" and scope.actor_id == state.reviewer
        ):
            updates = {"state": "active"}
        elif action == "rollback" and state.state == "active" and scope.actor_id == state.reviewer:
            updates = {"state": "rolled_back", "rollback_reason": body.rollback_reason}
        elif action == "retire" and state.state in {"rejected", "approved", "rolled_back"}:
            if scope.actor_id != state.reviewer:
                raise DataError(403, "PERSONALIZATION_REVIEWER_REQUIRED")
            updates = {"state": "retired"}
        else:
            raise DataError(409, "PERSONALIZATION_TRANSITION_UNAVAILABLE")
        return state.model_copy(update=updates)
