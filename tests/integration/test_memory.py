"""Actual PostgreSQL/pgvector/API tests plus optional actual Neo4j, synthetic only."""

import os
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import ActivityInput, CGMInput, InsulinInput, MealInput
from t1d_api.db.models import AccessGrant, AuditEvent, ConsentRecord, DataSource
from t1d_api.db.session import authorize
from t1d_api.memory_service import MemoryService
from t1d_api.memory_store import canonical_events
from t1d_memory.contracts import RetrievalRequest
from t1d_memory.graph import GraphUnavailable, Neo4jIndex

from .conftest import Case

pytestmark = pytest.mark.integration
WHEN = datetime(2020, 1, 1, tzinfo=UTC)


def seed(case: Case, count: int = 3) -> list[UUID]:
    identities = []
    for n in range(count):
        when = WHEN + timedelta(hours=4 * n)
        nutrition = {
            "carbohydrate_g": "30",
            "protein_g": "5",
            "fat_g": "2",
            "energy_kcal": "158",
            "reference_ref": "synthetic-food",
            "method_version": "1",
            "uncertainty_status": "unknown",
        }
        meal = MealInput.model_validate(
            {
                "source_event_ref": f"memory-meal-{n}",
                "event_time": when,
                "provenance": {
                    "source_type": "synthetic",
                    "source_ref": "synthetic:fixture",
                    "source_version": "1",
                    "recorded_at": when,
                },
                "status": "confirmed",
                "nutrition": nutrition,
                "components": [
                    {
                        "food_label": "idli",
                        "food_reference_id": "food.idli",
                        "portion_value": "100",
                        "portion_unit": "g",
                        "status": "confirmed",
                        "nutrition": nutrition,
                    }
                ],
            }
        )
        receipt = case.service.ingest(
            case.scope, case.principal, "meal", [meal], f"memory-{n}", uuid4()
        )
        identities.append(UUID(receipt["meal_ids"][0]))
        readings = [
            CGMInput.model_validate(
                {
                    "source_event_ref": f"memory-cgm-{n}-{i}",
                    "event_time": when + timedelta(minutes=i * 5),
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": when + timedelta(minutes=i * 5),
                    },
                    "glucose_value": str(100 + i),
                    "glucose_unit": "mg/dL",
                    "sensor_status": "valid",
                    "device_ref": "synthetic-device",
                }
            )
            for i in range(25)
        ]
        case.service.ingest(case.scope, case.principal, "cgm", readings, f"memory-cgm-{n}", uuid4())
    return identities


@pytest.mark.parametrize("meals,expected_queries", [(1, 26), (24, 28)])
def test_memory_canonical_reads_are_batched(case: Case, meals: int, expected_queries: int) -> None:
    seed(case, meals)
    statements: list[str] = []

    def capture(
        connection: object,
        cursor: object,
        statement: str,
        parameters: object,
        context: object,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(case.database.engine, "before_cursor_execute", capture)
    try:
        with case.database.sessions.begin() as session:
            rows = canonical_events(session, case.scope, datetime.now(UTC))
        assert len(rows) == 26 * meals
        assert len(statements) == expected_queries
        assert sum(row.kind == "meal" for row in rows) == meals
        assert sum(row.kind == "cgm" for row in rows) == 25 * meals
        assert all(row.data["components"] for row in rows if row.kind == "meal")
    finally:
        event.remove(case.database.engine, "before_cursor_execute", capture)


def test_memory_batches_context_and_rechecks_exact_source_version(case: Case) -> None:
    seed(case, 1)
    provenance = {
        "source_type": "synthetic",
        "source_ref": "synthetic:fixture",
        "source_version": "1",
        "recorded_at": WHEN,
    }
    insulin = InsulinInput.model_validate(
        {
            "source_event_ref": "batch-insulin",
            "event_time": WHEN,
            "provenance": provenance,
            "event_kind": "planned",
            "amount_value": "1",
            "amount_unit": "U",
            "insulin_type_ref": "fictional-not-a-dose-recommendation",
        }
    )
    case.service.ingest(case.scope, case.principal, "insulin", [insulin], "ctx-i", uuid4())
    with Session(case.admin) as session, session.begin():
        session.add(
            DataSource(
                study_id=case.scope.study_id,
                source_ref="synthetic:fixture",
                source_version="2",
                source_type="synthetic",
                approved=True,
                license_reference="authored-synthetic",
            )
        )
    activity = ActivityInput.model_validate(
        {
            "source_event_ref": "batch-activity",
            "event_time": WHEN,
            "provenance": {**provenance, "source_version": "2"},
            "activity_type": "fictional-motion",
            "start_at": WHEN,
            "end_at": WHEN + timedelta(minutes=1),
            "intensity_status": "unknown",
        }
    )
    case.service.ingest(case.scope, case.principal, "activity", [activity], "ctx-a", uuid4())
    with case.database.sessions.begin() as session:
        before = canonical_events(session, case.scope, datetime.now(UTC))
        assert {row.kind for row in before} == {"meal", "cgm", "insulin", "activity"}
        with Session(case.admin) as admin, admin.begin():
            admin.execute(
                update(DataSource)
                .where(
                    DataSource.study_id == case.scope.study_id,
                    DataSource.source_version == "2",
                )
                .values(approved=False)
            )
        # Same transaction must query approvals again, not reuse an ORM/cache value.
        after = canonical_events(session, case.scope, datetime.now(UTC))
        assert {row.kind for row in after} == {"meal", "cgm", "insulin"}
        assert len(after) == 27


def query(
    anchor: UUID, profile: str = "structured-v1", cutoff: datetime | None = None
) -> RetrievalRequest:
    return RetrievalRequest.model_validate(
        {
            "anchor_meal_id": anchor,
            "input_cutoff": cutoff or datetime.now(UTC),
            "retrieval_profile_version": profile,
            "limit": 5,
        }
    )


def test_memory_real_pgvector_ranking_and_idempotent_rebuild(case: Case) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    first = service.rebuild(case.scope, case.principal, uuid4())
    assert first.inserted == 3 and first.graph_status == "not_configured"
    second = service.rebuild(case.scope, case.principal, uuid4())
    assert second.inserted == 0 and second.retained == 3
    results = [
        service.retrieve(case.scope, case.principal, query(anchors[-1], p), uuid4())
        for p in ("structured-v1", "vector-v1")
    ]
    assert all(len(r.episodes) == 2 for r in results)
    assert all(e.vector_similarity == pytest.approx(1) for e in results[1].episodes)
    assert all(e.anchor_meal_id != anchors[-1] for e in results[0].episodes)
    with Session(case.admin) as session:
        assert (
            len(
                list(
                    session.scalars(
                        select(AuditEvent).where(AuditEvent.action == "memory_retrieval")
                    )
                )
            )
            == 2
        )
    with pytest.raises(DataError) as unavailable:
        service.retrieve(case.scope, case.principal, query(anchors[-1], "hybrid-v1"), uuid4())
    assert unavailable.value.code == "MEMORY_GRAPH_UNAVAILABLE"


def test_memory_late_materialization_does_not_backdate(case: Case) -> None:
    anchors = seed(case)
    before = datetime.now(UTC)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    result = service.retrieve(
        case.scope, case.principal, query(anchors[-1], cutoff=before), uuid4()
    )
    assert result.status == "abstained" and result.episodes == []


def test_memory_correction_invalidates_stale_projection_before_rebuild(case: Case) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    # Revise the first anchor into a draft: old snapshot must disappear immediately.
    draft = MealInput.model_validate(
        {
            "source_event_ref": "memory-meal-0",
            "event_time": WHEN,
            "provenance": {
                "source_type": "synthetic",
                "source_ref": "synthetic:fixture",
                "source_version": "1",
                "recorded_at": WHEN,
            },
            "revision": 2,
            "supersedes_id": anchors[0],
            "status": "draft",
            "components": [{"food_label": "idli"}],
        }
    )
    case.service.ingest(case.scope, case.principal, "meal", [draft], "memory-correction", uuid4())
    result = service.retrieve(case.scope, case.principal, query(anchors[-1]), uuid4())
    assert [e.anchor_meal_id for e in result.episodes] == [anchors[1]]
    assert service.rebuild(case.scope, case.principal, uuid4()).tombstoned == 1
    with pytest.raises(DBAPIError), case.database.sessions.begin() as session:
        authorize(session, case.scope, True)
        session.execute(text("UPDATE memory_episodes SET tombstoned=false WHERE tombstoned"))


def test_memory_source_withdrawal_invalidates_index(case: Case) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    with Session(case.admin) as session, session.begin():
        session.execute(update(DataSource).values(approved=False))
    with pytest.raises(DataError) as unavailable:
        service.retrieve(case.scope, case.principal, query(anchors[-1]), uuid4())
    assert unavailable.value.status == 404


def test_memory_read_only_can_retrieve_but_not_rebuild(case: Case) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    with Session(case.admin) as session, session.begin():
        session.execute(update(AccessGrant).values(can_write=False))
    assert (
        len(service.retrieve(case.scope, case.principal, query(anchors[-1]), uuid4()).episodes) == 2
    )
    with pytest.raises(DataError) as denied:
        service.rebuild(case.scope, case.principal, uuid4())
    assert denied.value.status == 404


def test_memory_future_cutoff_and_expired_principal(case: Case) -> None:
    service = MemoryService(case.database)
    with pytest.raises(DataError) as invalid:
        service.retrieve(
            case.scope,
            case.principal,
            query(uuid4(), cutoff=datetime.now(UTC) + timedelta(days=1)),
            uuid4(),
        )
    assert invalid.value.status == 422
    expired = case.principal.model_copy(update={"expires_at": WHEN})
    with pytest.raises(DataError) as denied:
        service.rebuild(case.scope, expired, uuid4())
    assert denied.value.status == 401


def test_memory_concurrent_rebuild_preserves_single_identity_set(case: Case) -> None:
    from concurrent.futures import ThreadPoolExecutor

    seed(case)
    service = MemoryService(case.database)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: service.rebuild(case.scope, case.principal, uuid4()), range(2))
        )
    assert sum(r.inserted for r in results) == 3
    with case.admin.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM memory_episodes")).scalar_one() == 3


@pytest.mark.parametrize("denial", ["grant", "consent", "role", "foreign"])
def test_memory_denial_and_no_foreign_scope_disclosure(case: Case, denial: str) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    scope = case.scope
    if denial == "role":
        case.principal = case.principal.model_copy(update={"roles": frozenset({Role.PARTICIPANT})})
    elif denial == "foreign":
        scope = type(scope)(scope.actor_id, case.foreign_study, case.foreign_patient)
    else:
        with Session(case.admin) as session, session.begin():
            if denial == "grant":
                session.execute(update(AccessGrant).values(revoked=True))
            else:
                session.add(
                    ConsentRecord(
                        study_id=scope.study_id,
                        patient_id=scope.patient_id,
                        version=2,
                        status="revoked",
                        effective_at=datetime.now(UTC),
                        actor_id=scope.actor_id,
                        synthetic=True,
                    )
                )
    with pytest.raises(DataError) as denied:
        service.retrieve(scope, case.principal, query(anchors[-1]), uuid4())
    assert denied.value.status == 404


def test_memory_rls_and_immutable_manifest(case: Case) -> None:
    seed(case)
    MemoryService(case.database).rebuild(case.scope, case.principal, uuid4())
    with case.database.sessions.begin() as session:
        # No scoped session context: direct query cannot enumerate any patient.
        assert session.execute(text("SELECT count(*) FROM memory_episodes")).scalar_one() == 0
    with pytest.raises(DBAPIError), case.database.sessions.begin() as session:
        authorize(session, case.scope, True)
        session.execute(text("UPDATE memory_episodes SET manifest='{}'::jsonb"))


def test_memory_actual_api_scoped_and_redacted(case: Case) -> None:
    anchors = seed(case)

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(
        Settings(environment="test"), enable_synthetic_memory=True, database=case.database
    )
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v1/patients/{case.scope.patient_id}"
    head = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client:
        assert client.post(base + "/memory/rebuild", headers=head, json={}).status_code == 200
        response = client.post(
            base + "/historical-retrievals",
            headers=head,
            json=query(anchors[-1], "vector-v1").model_dump(mode="json"),
        )
        assert response.status_code == 200 and len(response.json()["episodes"]) == 2
        assert response.json()["experimental"] is True
        invalid = client.post(
            base + "/historical-retrievals",
            headers=head,
            json={
                **query(anchors[-1]).model_dump(mode="json"),
                "limit": 10000,
                "private_marker": "do-not-echo-this",
            },
        )
        assert invalid.status_code == 422 and "do-not-echo-this" not in invalid.text


def test_memory_real_neo4j_projection_replay_isolation_and_outage(case: Case) -> None:
    uri = os.environ.get("T1D_TEST_NEO4J_URI")
    if not uri:
        pytest.skip("Run scripts/run_memory_tests.py for actual Neo4j qualification")
    graph = Neo4jIndex(uri, "neo4j", os.environ["T1D_TEST_NEO4J_PASSWORD"])
    try:
        anchors = seed(case)
        service = MemoryService(case.database, graph)
        assert service.rebuild(case.scope, case.principal, uuid4()).graph_status == "synchronized"
        assert service.rebuild(case.scope, case.principal, uuid4()).graph_status == "synchronized"
        result = service.retrieve(
            case.scope, case.principal, query(anchors[-1], "hybrid-v1"), uuid4()
        )
        assert len(result.episodes) == 2
        assert all(e.graph_similarity == pytest.approx(1) for e in result.episodes)
        with pytest.raises(GraphUnavailable):
            graph.similarities(
                case.foreign_study,
                case.foreign_patient,
                [str(result.episodes[0].episode_id)],
                ("food.idli",),
                datetime.now(UTC),
                service.rebuild(case.scope, case.principal, uuid4()).index_watermark,
            )
        graph.close()
        with pytest.raises(DataError) as outage:
            service.retrieve(case.scope, case.principal, query(anchors[-1], "hybrid-v1"), uuid4())
        assert outage.value.code == "MEMORY_GRAPH_UNAVAILABLE"
    finally:
        graph.close()


def test_memory_real_graph_service_stop_and_restore(case: Case) -> None:
    from neo4j import GraphDatabase
    from neo4j.exceptions import ServiceUnavailable

    name = os.getenv("T1D_TEST_NEO4J_CONTAINER", "")
    if not name:
        pytest.skip("Requires the disposable Neo4j runner")
    assert re.fullmatch(r"t1d-memory-tests-[a-f0-9]{12}", name)

    def docker(*args: str) -> str:
        return subprocess.check_output(
            ["docker", *args],
            text=True,
            stderr=subprocess.PIPE,
            timeout=25,
        ).strip()

    assert (
        docker(
            "inspect",
            "--format",
            '{{index .Config.Labels "t1d.purpose"}}',
            name,
        )
        == "disposable-memory-tests"
    )
    anchors = seed(case)
    password = os.environ["T1D_TEST_NEO4J_PASSWORD"]
    graph = Neo4jIndex(os.environ["T1D_TEST_NEO4J_URI"], "neo4j", password)
    service = MemoryService(case.database, graph)
    try:
        assert service.rebuild(case.scope, case.principal, uuid4()).graph_status == "synchronized"
        request = query(anchors[-1], "hybrid-v1")
        assert len(service.retrieve(case.scope, case.principal, request, uuid4()).episodes) == 2
        docker("stop", "--time", "10", name)
        try:
            with pytest.raises(DataError) as unavailable:
                service.retrieve(case.scope, case.principal, request, uuid4())
            assert unavailable.value.code == "MEMORY_GRAPH_UNAVAILABLE"
        finally:
            docker("start", name)
    finally:
        graph.close()
    address = docker("port", name, "7687/tcp")
    assert re.fullmatch(r"127[.]0[.]0[.]1:[0-9]+", address)
    uri = "bolt://" + address
    with GraphDatabase.driver(uri, auth=("neo4j", password), connection_timeout=2) as probe:
        deadline = time.monotonic() + 90
        while True:
            try:
                probe.verify_connectivity()
                break
            except ServiceUnavailable:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
    recovered = Neo4jIndex(uri, "neo4j", password)
    try:
        service = MemoryService(case.database, recovered)
        rebuild = service.rebuild(case.scope, case.principal, uuid4())
        assert rebuild.graph_status == "synchronized" and rebuild.inserted == 0
        result = service.retrieve(
            case.scope,
            case.principal,
            query(anchors[-1], "hybrid-v1"),
            uuid4(),
        )
        assert len(result.episodes) == 2
    finally:
        recovered.close()


@pytest.mark.parametrize("case", ["0002_runtime_chunk_guard"], indirect=True)
def test_upgrade_populated_phase02_to_memory(case: Case) -> None:
    from alembic import command
    from alembic.config import Config

    anchors = seed(case)
    with case.admin.connect() as connection:
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == "0002_runtime_chunk_guard"
        )
    command.upgrade(Config("alembic.ini"), "head")
    command.upgrade(Config("alembic.ini"), "head")
    assert case.database.check()
    service = MemoryService(case.database)
    assert service.rebuild(case.scope, case.principal, uuid4()).inserted == 3
    pinned_query = query(anchors[-1], "vector-v1")
    first = service.retrieve(case.scope, case.principal, pinned_query, uuid4())
    second = service.retrieve(case.scope, case.principal, pinned_query, uuid4())
    assert len(first.episodes) == 2
    assert first.episodes == second.episodes and first.reason_codes == second.reason_codes


def test_required_retrieval_audit_failure_withholds_evidence(case: Case) -> None:
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    with case.admin.begin() as connection:
        connection.execute(text("REVOKE INSERT ON audit_events FROM t1d_runtime"))
    with pytest.raises(DataError) as unavailable:
        service.retrieve(case.scope, case.principal, query(anchors[-1]), uuid4())
    assert unavailable.value.status == 503


def test_characterize_uncommitted_correction_replay_gap(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from typing import Any

    from t1d_api.data import service as ingestion

    anchors = seed(case)
    memory = MemoryService(case.database)
    memory.rebuild(case.scope, case.principal, uuid4())
    correction = MealInput.model_validate(
        {
            "source_event_ref": "memory-meal-0",
            "event_time": WHEN,
            "provenance": {
                "source_type": "synthetic",
                "source_ref": "synthetic:fixture",
                "source_version": "1",
                "recorded_at": WHEN,
            },
            "revision": 2,
            "supersedes_id": anchors[0],
            "status": "draft",
            "components": [{"food_label": "idli"}],
        }
    )
    stamped, release = Event(), Event()
    real_audit = ingestion.audit

    def pause_before_commit(*args: Any, **kwargs: Any) -> None:
        real_audit(*args, **kwargs)
        stamped.set()
        assert release.wait(10), "Writer barrier timed out"

    monkeypatch.setattr(ingestion, "audit", pause_before_commit)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(
            case.service.ingest,
            case.scope,
            case.principal,
            "meal",
            [correction],
            "memory-commit-race",
            uuid4(),
        )
        try:
            assert stamped.wait(5), "Correction never reached the transaction barrier"
            original_request = query(anchors[-1])
            before = memory.retrieve(case.scope, case.principal, original_request, uuid4())
        finally:
            release.set()
        pending.result(timeout=5)
    after = memory.retrieve(case.scope, case.principal, original_request, uuid4())
    # Characterizes a known failure against V2 D01. Replace with equality after pinning.
    assert {e.anchor_meal_id for e in before.episodes} == set(anchors[:2])
    assert [e.anchor_meal_id for e in after.episodes] == [anchors[1]]


def test_consent_revocation_serializes_with_retrieval_and_denies_retry(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from typing import Any

    from t1d_api import memory_service
    from t1d_memory.contracts import Evidence
    from t1d_memory.ranking import rank as original_rank

    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = query(anchors[-1])
    backend: Queue[int] = Queue()
    revocations = []

    def revoke() -> None:
        with Session(case.admin) as session, session.begin():
            backend.put(session.execute(text("SELECT pg_backend_pid()")).scalar_one())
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

    with ThreadPoolExecutor(max_workers=1) as pool:

        def rank_while_revocation_waits(*args: Any, **kwargs: Any) -> list[Evidence]:
            pending = pool.submit(revoke)
            revocations.append(pending)
            pid = backend.get(timeout=5)
            deadline = time.monotonic() + 5
            with case.admin.connect() as monitor:
                while not monitor.execute(
                    text("SELECT pg_blocking_pids(:pid)"),
                    {"pid": pid},
                ).scalar_one():
                    assert not pending.done(), "Revocation committed before the retrieval lock"
                    assert time.monotonic() < deadline, "No lock wait observed"
                    time.sleep(0.02)
            return original_rank(*args, **kwargs)

        monkeypatch.setattr(memory_service, "rank", rank_while_revocation_waits)
        assert service.retrieve(case.scope, case.principal, request, uuid4()).episodes
    assert len(revocations) == 1
    revocations[0].result(timeout=0)
    # The access control transaction serialized after the first audited retrieval.
    with pytest.raises(DataError) as denied:
        service.retrieve(case.scope, case.principal, request, uuid4())
    assert denied.value.status == 404
    with Session(case.admin) as session:
        assert (
            len(
                list(
                    session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.action == "memory_retrieval",
                        )
                    )
                )
            )
            == 1
        )
