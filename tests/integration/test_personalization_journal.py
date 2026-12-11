"""Real database qualification using authored synthetic forecast-window fixtures."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from t1d_api import personalization_store
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import CGMInput
from t1d_api.data.service import audit
from t1d_api.db.models import AccessGrant, ConsentRecord
from t1d_api.db.session import Scope
from t1d_api.metabolic_inputs import MetabolicInputs, capture_metabolic_inputs
from t1d_api.personalization_store import (
    CandidateRegistration,
    CandidateRevision,
    CandidateState,
    CandidateTransition,
    PersonalizationJournal,
)
from t1d_api.synthetic_forecast.contracts import ForecastRequest, Profile
from t1d_api.synthetic_forecast.input_manifest import prepare_manifest
from t1d_api.synthetic_forecast.persistence import POLICY, ForecastSource, StoredForecast

from .conftest import Case

pytestmark = pytest.mark.integration


def delegate(case: Case) -> tuple[Scope, Principal]:
    identity = uuid4()
    scope = replace(case.scope, actor_id=identity)
    principal = case.principal.model_copy(update={"subject_id": identity})
    with Session(case.admin) as session, session.begin():
        session.add(
            AccessGrant(
                study_id=scope.study_id,
                patient_id=scope.patient_id,
                actor_id=identity,
                can_read=True,
                can_write=True,
                valid_until=principal.expires_at,
                approved_by=case.principal.subject_id,
                revoked=False,
            )
        )
    return scope, principal


def seed_windows(case: Case, *, latest_age_seconds: int = 600) -> MetabolicInputs:
    now = datetime.now(UTC)
    readings = []
    for index in range(36):
        when = now - timedelta(minutes=5 * (35 - index), seconds=latest_age_seconds)
        readings.append(
            CGMInput.model_validate(
                {
                    "source_event_ref": f"journal-{index}",
                    "event_time": when,
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": when,
                    },
                    "glucose_value": "110",
                    "glucose_unit": "mg/dL",
                    "sensor_status": "valid",
                    "device_ref": "synthetic-journal",
                }
            )
        )
    case.service.ingest(case.scope, case.principal, "cgm", readings, "journal-cgm", uuid4())
    return capture_metabolic_inputs(case.database, case.scope, kinds=("cgm",))


def fixture_manifest(
    case: Case, inputs: MetabolicInputs, scope: Scope, block: int, profile: Profile
) -> UUID:
    # The authored fixture assigns synthetic historical clock/availability evidence.
    # The production forecast entry point accepts only a fresh committed database view.
    rows = tuple(
        event.model_copy(update={"available_at": event.event_time})
        for event in inputs.events[block * 12 : (block + 1) * 12]
    )
    cutoff = rows[-1].event_time
    manifest = prepare_manifest(
        scope,
        MetabolicInputs(cutoff, rows),
        ForecastRequest(input_cutoff=cutoff, model_profile=profile),
        retention_policy_ref=POLICY,
        retention=timedelta(hours=24),
        audit_reference=uuid4(),
    )
    stored = StoredForecast(
        inputs=manifest,
        sources=tuple(
            ForecastSource(
                revision_id=event.id,
                study_id=scope.study_id,
                patient_id=scope.patient_id,
                source_ref="synthetic:fixture",
                source_version="1",
            )
            for event in sorted(rows, key=lambda event: event.id)
        ),
    )
    with Session(case.admin) as session, session.begin():
        session.execute(
            text(
                "INSERT INTO forecast_manifests "
                "(id,study_id,patient_id,captured_at,expires_at,digest,manifest) VALUES "
                "(:id,:study,:patient,:cutoff,:expiry,:digest,CAST(:manifest AS jsonb))"
            ),
            {
                "id": manifest.id,
                "study": scope.study_id,
                "patient": scope.patient_id,
                "cutoff": cutoff,
                "expiry": manifest.expires_at,
                "digest": stored.digest(),
                "manifest": stored.model_dump_json(),
            },
        )
        audit(session, scope, "forecast_capture", "forecast", manifest.id, manifest.audit_reference)
    return manifest.id


@pytest.mark.parametrize("case", ["0008_scoped_source_locks"], indirect=True)
@pytest.mark.parametrize(
    "ordering", ["normal", "consent-first", "consent-last", "source-first", "source-last"]
)
def test_personalization_persists_and_serializes_activation(
    case: Case, ordering: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = seed_windows(case)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    assert case.database.check()
    evaluator, evaluating = delegate(case)
    reviewer, reviewing = delegate(case)
    service = PersonalizationJournal(case.database)
    baseline = fixture_manifest(case, inputs, case.scope, 0, "persistence-v1")
    candidate = fixture_manifest(case, inputs, case.scope, 0, "linear-v1")
    evaluation = fixture_manifest(case, inputs, evaluator, 1, "linear-v1")
    request = CandidateRegistration(baseline_manifest=baseline, candidate_manifest=candidate)

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    route = f"/api/v2/patients/{case.scope.patient_id}/synthetic-personalization"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    off = create_app(Settings(environment="test"), database=case.database)
    with TestClient(off) as client:
        assert (
            client.post(route, headers=headers, json=request.model_dump(mode="json")).status_code
            == 404
        )
    app = create_app(
        Settings(environment="test"), database=case.database, enable_synthetic_personalization=True
    )
    with TestClient(app) as client:
        assert (
            client.post(route, headers=headers, json=request.model_dump(mode="json")).status_code
            == 401
        )
        app.dependency_overrides[get_authenticator] = Auth
        if ordering == "normal":
            with case.admin.begin() as connection:
                connection.execute(text("REVOKE INSERT ON audit_events FROM t1d_runtime"))
            try:
                denied = client.post(route, headers=headers, json=request.model_dump(mode="json"))
                assert denied.status_code == 503
            finally:
                with case.admin.begin() as connection:
                    assert (
                        connection.execute(
                            text("SELECT count(*) FROM personalization_journal")
                        ).scalar_one()
                        == 0
                    )
                    connection.execute(text("GRANT INSERT ON audit_events TO t1d_runtime"))
        registered = client.post(route, headers=headers, json=request.model_dump(mode="json"))
        assert registered.status_code == 201, registered.text
        identity = UUID(registered.json()["candidate"]["identity"])
        assert (
            client.get(f"{route}/{identity}", headers=headers).json()["revisions"][0]["revision"]
            == 1
        )
    with pytest.raises(DataError, match="TRANSITION_UNAVAILABLE"):
        service.advance(
            case.scope,
            case.principal,
            identity,
            CandidateTransition(expected_revision=1, action="activate"),
            uuid4(),
        )
    evaluate = CandidateTransition(expected_revision=1, action="evaluate", manifest_id=evaluation)
    with pytest.raises(DataError, match="EVIDENCE_MISMATCH"):
        service.advance(case.scope, case.principal, identity, evaluate, uuid4())
    assert (
        service.advance(evaluator, evaluating, identity, evaluate, uuid4()).candidate.state
        == "evaluated"
    )
    approve = CandidateTransition(expected_revision=2, action="approve")
    with pytest.raises(DataError, match="INDEPENDENT_REVIEW"):
        service.advance(evaluator, evaluating, identity, approve, uuid4())
    assert (
        service.advance(reviewer, reviewing, identity, approve, uuid4()).candidate.state
        == "approved"
    )

    activate = CandidateTransition(expected_revision=3, action="activate")

    def withdraw() -> None:
        with Session(case.admin) as session, session.begin():
            if ordering.startswith("consent"):
                session.add(
                    ConsentRecord(
                        study_id=case.scope.study_id,
                        patient_id=case.scope.patient_id,
                        version=2,
                        status="revoked",
                        effective_at=datetime.now(UTC),
                        actor_id=case.scope.actor_id,
                        synthetic=True,
                    )
                )
            else:
                session.execute(
                    text("UPDATE data_sources SET approved=false WHERE study_id=:study"),
                    {"study": case.scope.study_id},
                )

    if ordering.endswith("first"):
        withdraw()
        with pytest.raises(DataError):
            service.advance(reviewer, reviewing, identity, activate, uuid4())
        with case.admin.connect() as connection:
            assert (
                connection.execute(
                    text("SELECT count(*) FROM personalization_journal")
                ).scalar_one()
                == 3
            )
        return
    if ordering.endswith("last"):
        reached, finish, writer_started = Event(), Event(), Event()
        original = personalization_store._append

        def pause(
            session: Session, scope: Scope, state: CandidateState, revision: int, correlation: UUID
        ) -> CandidateRevision:
            reached.set()
            assert finish.wait(5)
            return original(session, scope, state, revision, correlation)

        def writer() -> None:
            writer_started.set()
            withdraw()

        monkeypatch.setattr(personalization_store, "_append", pause)
        with ThreadPoolExecutor(max_workers=2) as pool:
            release = pool.submit(service.advance, reviewer, reviewing, identity, activate, uuid4())
            try:
                assert reached.wait(5)
                revoke = pool.submit(writer)
                assert writer_started.wait(5)
                with pytest.raises(TimeoutError):
                    revoke.result(timeout=0.2)
            finally:
                finish.set()
            assert release.result(timeout=5).candidate.state == "active"
            revoke.result(timeout=5)
        with pytest.raises(DataError):
            service.history(reviewer, reviewing, identity, uuid4())
        return

    assert (
        service.advance(reviewer, reviewing, identity, activate, uuid4()).candidate.state
        == "active"
    )
    monitor_id = fixture_manifest(case, inputs, reviewer, 2, "linear-v1")
    monitor = CandidateTransition(expected_revision=4, action="monitor", manifest_id=monitor_id)
    assert (
        len(service.advance(reviewer, reviewing, identity, monitor, uuid4()).candidate.monitors)
        == 1
    )
    rollback = CandidateTransition(
        expected_revision=5, action="rollback", rollback_reason="monitoring_concern"
    )
    assert (
        service.advance(reviewer, reviewing, identity, rollback, uuid4()).candidate.state
        == "rolled_back"
    )
    retire = CandidateTransition(expected_revision=6, action="retire")
    assert (
        service.advance(reviewer, reviewing, identity, retire, uuid4()).candidate.state == "retired"
    )
    history = service.history(reviewer, reviewing, identity, uuid4())
    assert [revision.revision for revision in history] == list(range(1, 8))
    assert all(revision.candidate.baseline.manifest_id == baseline for revision in history)
    with pytest.raises(RuntimeError, match="journal is populated"):
        command.downgrade(config, "0008_scoped_source_locks")
