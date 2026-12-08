"""Actual PostgreSQL/pgvector/API tests plus optional actual Neo4j, synthetic only."""

import os
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta
from math import ceil
from statistics import median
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
from t1d_api.db.session import Scope, authorize
from t1d_api.memory_service import MemoryService
from t1d_api.memory_store import canonical_events
from t1d_memory.contracts import RetrievalRequest, SnapshotCaptureRequest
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


@pytest.mark.parametrize("profile", ["structured-v1", "vector-v1", "hybrid-v1"])
def test_snapshot_profile_endpoint_latency(
    case: Case, request: pytest.FixtureRequest, profile: str
) -> None:
    graph = None
    if profile == "hybrid-v1":
        uri = os.environ.get("T1D_TEST_NEO4J_URI")
        if not uri:
            pytest.skip("Run scripts/run_memory_tests.py for the hybrid profile")
        graph = Neo4jIndex(uri, "neo4j", os.environ["T1D_TEST_NEO4J_PASSWORD"])

    meal_count = 12
    samples = 24
    try:
        anchors = seed(case, meal_count)
        MemoryService(case.database, graph).rebuild(case.scope, case.principal, uuid4())
        app = create_app(
            Settings(environment="test"),
            enable_synthetic_memory=True,
            database=case.database,
            memory_graph=graph,
        )

        class Auth:
            async def authenticate(self, request: object) -> Principal:
                return case.principal

        app.dependency_overrides[get_authenticator] = Auth
        headers = {"X-Study-ID": str(case.scope.study_id)}
        route = f"/api/v1/patients/{case.scope.patient_id}/memory/snapshots"
        body = {"anchor_meal_id": str(anchors[-1]), "retrieval_profile_version": profile}
        durations = []
        with TestClient(app) as client:
            for _ in range(samples + 1):
                started = time.perf_counter()
                response = client.post(route, headers=headers, json=body)
                durations.append((time.perf_counter() - started) * 1000)
                assert response.status_code == 200
                assert response.headers["Cache-Control"] == "no-store"
                evidence = response.json()["result"]
                assert evidence["status"] == "evidence"
                assert evidence["retrieval_profile_version"] == profile
                assert len(evidence["episodes"]) == 5
    finally:
        if graph is not None:
            graph.close()

    first, *warm = durations
    p95 = sorted(warm)[ceil(0.95 * len(warm)) - 1]
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(
            f"phase05_snapshot_latency profile={profile} history_meals={meal_count - 1} "
            f"warm_requests={len(warm)} failures=0 abstentions=0 first_ms={first:.1f} "
            f"warm_p50_ms={median(warm):.1f} warm_p95_ms={p95:.1f}"
        )


def test_memory_real_graph_service_stop_and_restore(snapshot_case: Case) -> None:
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
    case = snapshot_case
    anchors = seed(case)
    password = os.environ["T1D_TEST_NEO4J_PASSWORD"]
    graph = Neo4jIndex(os.environ["T1D_TEST_NEO4J_URI"], "neo4j", password)
    service = MemoryService(case.database, graph)
    try:
        assert service.rebuild(case.scope, case.principal, uuid4()).graph_status == "synchronized"
        request = query(anchors[-1], "hybrid-v1")
        assert len(service.retrieve(case.scope, case.principal, request, uuid4()).episodes) == 2
        capture = SnapshotCaptureRequest(
            anchor_meal_id=anchors[-1], retrieval_profile_version="hybrid-v1"
        )
        pinned = service.capture(case.scope, case.principal, capture, uuid4())
        docker("stop", "--time", "10", name)
        try:
            with pytest.raises(DataError) as unavailable:
                service.retrieve(case.scope, case.principal, request, uuid4())
            assert unavailable.value.code == "MEMORY_GRAPH_UNAVAILABLE"
            with pytest.raises(DataError) as fresh:
                service.capture(case.scope, case.principal, capture, uuid4())
            assert fresh.value.code == "MEMORY_GRAPH_UNAVAILABLE"
            replayed = service.replay(case.scope, case.principal, pinned.snapshot_id, uuid4())
            assert replayed.result.episodes == pinned.result.episodes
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
        assert (
            len(service.capture(case.scope, case.principal, capture, uuid4()).result.episodes) == 2
        )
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


def test_snapshot_late_commit_preserves_replay_until_consent_withdrawal(
    snapshot_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from typing import Any

    from t1d_api.data import service as ingestion

    case = snapshot_case
    anchors = seed(case)
    memory = MemoryService(case.database)
    memory.rebuild(case.scope, case.principal, uuid4())
    with Session(case.admin) as session, session.begin():
        session.add(
            DataSource(
                study_id=case.scope.study_id,
                source_ref="synthetic:fixture",
                source_version="2",
                source_type="model",
                approved=True,
                license_reference="synthetic-qualification-only",
            )
        )
    correction = MealInput.model_validate(
        {
            "source_event_ref": "memory-meal-0",
            "event_time": WHEN,
            "provenance": {
                "source_type": "model",
                "source_ref": "synthetic:fixture",
                "source_version": "2",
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
            request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
            before = memory.capture(case.scope, case.principal, request, uuid4())
        finally:
            release.set()
        correction_receipt = pending.result(timeout=5)
    with case.admin.connect() as connection:
        correction_row = connection.execute(
            text("SELECT available_at,quality_state FROM event_revisions WHERE id=:id"),
            {"id": UUID(correction_receipt["meal_ids"][0])},
        ).one()
        assert correction_row.available_at <= before.captured_at
        assert correction_row.quality_state == "quarantined"
    assert {e.anchor_meal_id for e in before.result.episodes} == set(anchors[:2])
    for _ in range(2):
        replay = memory.replay(case.scope, case.principal, before.snapshot_id, uuid4())
        assert replay.snapshot_sha256 == before.snapshot_sha256
        assert replay.result.episodes == before.result.episodes
        assert replay.result.audit_reference != before.result.audit_reference
    after = memory.capture(case.scope, case.principal, request, uuid4())
    assert [e.anchor_meal_id for e in after.result.episodes] == [anchors[1]]
    assert after.snapshot_id != before.snapshot_id

    with Session(case.admin) as session, session.begin():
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
    denied_release = uuid4()
    with pytest.raises(DataError) as denied:
        memory.replay(case.scope, case.principal, before.snapshot_id, denied_release)
    assert denied.value.status == 404
    with Session(case.admin) as session:
        released = session.scalar(
            select(AuditEvent.id).where(
                AuditEvent.correlation_id == denied_release,
                AuditEvent.action == "memory_snapshot_replay",
            )
        )
    assert released is None


@pytest.mark.parametrize("changed", [0, 2])
def test_snapshot_fresh_withholds_concurrent_historical_or_query_meal_change(
    snapshot_case: Case, monkeypatch: pytest.MonkeyPatch, changed: int
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from t1d_api.memory_snapshots import RankingInputs
    from t1d_memory.contracts import RetrievalResult

    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    rank = service.rank_result
    correction = MealInput.model_validate(
        {
            "source_event_ref": f"memory-meal-{changed}",
            "event_time": WHEN + timedelta(hours=4 * changed),
            "provenance": {
                "source_type": "synthetic",
                "source_ref": "synthetic:fixture",
                "source_version": "1",
                "recorded_at": WHEN + timedelta(hours=4 * changed),
            },
            "revision": 2,
            "supersedes_id": anchors[changed],
            "status": "draft",
            "components": [{"food_label": "idli"}],
        }
    )
    with ThreadPoolExecutor(max_workers=1) as pool:

        def revise_and_rank(inputs: RankingInputs, identity: UUID, cid: UUID) -> RetrievalResult:
            future = pool.submit(
                case.service.ingest,
                case.scope,
                case.principal,
                "meal",
                [correction],
                "meal-changed-during-rank",
                uuid4(),
            )
            future.result(timeout=5)
            return rank(inputs, identity, cid)

        monkeypatch.setattr(service, "rank_result", revise_and_rank)
        with pytest.raises(DataError) as exc:
            service.capture(
                case.scope,
                case.principal,
                SnapshotCaptureRequest(anchor_meal_id=anchors[-1]),
                uuid4(),
            )
    assert exc.value.code == "MEMORY_SNAPSHOT_CHANGED"
    with case.admin.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM memory_retrieval_snapshots")).scalar_one()
            == 0
        )


def test_snapshot_replay_checks_scope_expiry_and_revocation(snapshot_case: Case) -> None:
    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
    short = MemoryService(case.database, snapshot_ttl_seconds=1)
    expired = short.capture(case.scope, case.principal, request, uuid4())
    active = service.capture(case.scope, case.principal, request, uuid4())
    assert expired.expires_at - expired.captured_at == timedelta(seconds=1)
    assert active.expires_at - active.captured_at == timedelta(hours=24)
    with case.admin.connect() as connection:
        deadline = time.monotonic() + 5
        while connection.execute(
            text("SELECT clock_timestamp()<:expires"), {"expires": expired.expires_at}
        ).scalar_one():
            assert time.monotonic() < deadline
            time.sleep(0.02)
    with pytest.raises(DBAPIError), case.admin.begin() as connection:
        connection.execute(
            text("UPDATE memory_retrieval_snapshots SET digest=digest WHERE id=:id"),
            {"id": active.snapshot_id},
        )
    for identity in (expired.snapshot_id, uuid4()):
        with pytest.raises(DataError) as exc:
            service.replay(case.scope, case.principal, identity, uuid4())
        assert exc.value.status == 404 and exc.value.code == "MEMORY_SNAPSHOT_UNAVAILABLE"

    for study, patient in (
        (case.scope.study_id, case.foreign_patient),
        (case.foreign_study, case.scope.patient_id),
    ):
        with pytest.raises(DataError) as denied:
            service.replay(
                Scope(case.scope.actor_id, study, patient),
                case.principal,
                active.snapshot_id,
                uuid4(),
            )
        assert denied.value.status == 404

    with Session(case.admin) as session, session.begin():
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
    with pytest.raises(DataError) as denied:
        service.replay(case.scope, case.principal, active.snapshot_id, uuid4())
    assert denied.value.status == 404


def test_snapshot_capture_and_replay_require_audit_commit(snapshot_case: Case) -> None:
    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
    original = service.capture(case.scope, case.principal, request, uuid4())
    with case.admin.begin() as connection:
        connection.execute(text("REVOKE INSERT ON audit_events FROM t1d_runtime"))
    with pytest.raises(DataError) as capture:
        service.capture(case.scope, case.principal, request, uuid4())
    with pytest.raises(DataError) as replay:
        service.replay(case.scope, case.principal, original.snapshot_id, uuid4())
    assert capture.value.status == replay.value.status == 503
    with case.admin.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM memory_retrieval_snapshots")).scalar_one()
            == 1
        )


def test_snapshot_withholds_tampered_vector_and_replay_from_withdrawn_source(
    snapshot_case: Case,
) -> None:
    import json

    from t1d_memory.ranking import embed

    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(
        anchor_meal_id=anchors[-1], retrieval_profile_version="vector-v1"
    )
    pinned = service.capture(case.scope, case.principal, request, uuid4())
    evidence = pinned.result.episodes[0]
    with case.admin.begin() as connection:
        connection.execute(
            text("UPDATE memory_episodes SET embedding=CAST(:vector AS vector) WHERE id=:id"),
            {"vector": json.dumps(embed(("unrelated-food",))), "id": evidence.episode_id},
        )
    with pytest.raises(DataError) as inconsistent:
        service.capture(case.scope, case.principal, request, uuid4())
    assert inconsistent.value.code == "MEMORY_PROJECTION_INCONSISTENT"
    replay = service.replay(case.scope, case.principal, pinned.snapshot_id, uuid4())
    assert replay.result.episodes == pinned.result.episodes
    with case.admin.begin() as connection:
        connection.execute(
            update(DataSource)
            .where(
                DataSource.study_id == case.scope.study_id,
                DataSource.source_ref == "synthetic:fixture",
            )
            .values(approved=False)
        )
    with pytest.raises(DataError) as unavailable:
        service.replay(case.scope, case.principal, pinned.snapshot_id, uuid4())
    assert unavailable.value.code == "MEMORY_SNAPSHOT_UNAVAILABLE"


def test_snapshot_withdrawal_committed_during_ranking_blocks_release(
    snapshot_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from t1d_api.memory_snapshots import RankingInputs
    from t1d_memory.contracts import RetrievalResult

    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
    previous = service.capture(case.scope, case.principal, request, uuid4())
    rank = service.rank_result

    def withdraw_then_rank(inputs: RankingInputs, identity: UUID, cid: UUID) -> RetrievalResult:
        with Session(case.admin) as session, session.begin():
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
        return rank(inputs, identity, cid)

    monkeypatch.setattr(service, "rank_result", withdraw_then_rank)
    with pytest.raises(DataError) as capture:
        service.capture(case.scope, case.principal, request, uuid4())
    with pytest.raises(DataError) as replay:
        service.replay(case.scope, case.principal, previous.snapshot_id, uuid4())
    assert capture.value.status == replay.value.status == 404
    with case.admin.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM memory_retrieval_snapshots")).scalar_one()
            == 1
        )


def test_snapshot_api_capture_and_replay_use_protected_contract(snapshot_case: Case) -> None:
    case = snapshot_case
    anchors = seed(case)
    MemoryService(case.database).rebuild(case.scope, case.principal, uuid4())
    app = create_app(
        Settings(environment="test"), enable_synthetic_memory=True, database=case.database
    )

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app.dependency_overrides[get_authenticator] = Auth
    headers = {"X-Study-ID": str(case.scope.study_id)}
    route = f"/api/v1/patients/{case.scope.patient_id}/memory/snapshots"
    with TestClient(app) as client:
        first = client.post(route, headers=headers, json={"anchor_meal_id": str(anchors[-1])})
        assert first.status_code == 200 and first.headers["Cache-Control"] == "no-store"
        snapshot = first.json()
        assert snapshot["schema_version"] == "2.0" and snapshot["operation"] == "capture"
        assert snapshot["anchor_meal_revision_id"] == str(anchors[-1])
        assert len(snapshot["result"]["episodes"]) == 2
        second = client.post(f"{route}/{snapshot['snapshot_id']}/replay", headers=headers)
        assert second.status_code == 200 and second.headers["Cache-Control"] == "no-store"
        assert second.json()["operation"] == "replay"
        assert second.json()["snapshot_sha256"] == snapshot["snapshot_sha256"]
        assert second.json()["result"]["episodes"] == snapshot["result"]["episodes"]


@pytest.mark.parametrize("snapshot", [False, True])
def test_consent_revocation_serializes_with_retrieval_and_denies_retry(
    case: Case, monkeypatch: pytest.MonkeyPatch, snapshot: bool
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from typing import Any

    from t1d_api import memory_service
    from t1d_api.memory_snapshots import MemorySnapshot, save_snapshot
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

        def start_blocked_withdrawal() -> None:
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

        def rank_while_revocation_waits(*args: Any, **kwargs: Any) -> list[Evidence]:
            start_blocked_withdrawal()
            return original_rank(*args, **kwargs)

        def save_while_revocation_waits(
            session: Session, scope: Scope, captured: MemorySnapshot
        ) -> None:
            start_blocked_withdrawal()
            save_snapshot(session, scope, captured)

        if snapshot:
            monkeypatch.setattr(memory_service, "save_snapshot", save_while_revocation_waits)
            captured = service.capture(
                case.scope,
                case.principal,
                SnapshotCaptureRequest(anchor_meal_id=anchors[-1]),
                uuid4(),
            )
            assert captured.result.episodes
        else:
            monkeypatch.setattr(memory_service, "rank", rank_while_revocation_waits)
            assert service.retrieve(case.scope, case.principal, request, uuid4()).episodes
    assert len(revocations) == 1
    revocations[0].result(timeout=0)
    # The access control transaction serialized after the first audited retrieval.
    with pytest.raises(DataError) as denied:
        if snapshot:
            service.replay(case.scope, case.principal, captured.snapshot_id, uuid4())
        else:
            service.retrieve(case.scope, case.principal, request, uuid4())
    assert denied.value.status == 404
    with Session(case.admin) as session:
        assert (
            len(
                list(
                    session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.action
                            == ("memory_snapshot_capture" if snapshot else "memory_retrieval"),
                        )
                    )
                )
            )
            == 1
        )


@pytest.mark.parametrize("case", ["0003_memory"], indirect=True)
def test_snapshot_migration_preserves_populated_phase05(case: Case) -> None:
    from alembic import command
    from alembic.config import Config

    anchors = seed(case)
    service = MemoryService(case.database)
    assert service.rebuild(case.scope, case.principal, uuid4()).inserted == 3
    command.upgrade(Config("alembic.ini"), "head")
    assert case.database.check()
    saved = service.capture(
        case.scope, case.principal, SnapshotCaptureRequest(anchor_meal_id=anchors[-1]), uuid4()
    )
    assert len(saved.result.episodes) == 2
    assert service.rebuild(case.scope, case.principal, uuid4()).inserted == 0
    assert (
        MemoryService(case.database)
        .replay(case.scope, case.principal, saved.snapshot_id, uuid4())
        .result.episodes
        == saved.result.episodes
    )


def test_snapshot_insert_failure_atomic_and_concurrent_capture(
    snapshot_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from t1d_api import memory_service
    from t1d_api.memory_snapshots import RankingInputs
    from t1d_memory.contracts import RetrievalResult

    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
    with case.admin.begin() as connection:
        connection.execute(text("REVOKE INSERT ON memory_retrieval_snapshots FROM t1d_runtime"))
    with pytest.raises(DataError, match="MEMORY_SNAPSHOT_UNAVAILABLE"):
        service.capture(case.scope, case.principal, request, uuid4())
    with case.admin.begin() as connection:
        assert not connection.execute(text("SELECT * FROM memory_retrieval_snapshots")).first()
        assert not connection.execute(
            select(AuditEvent).where(AuditEvent.action == "memory_snapshot_capture")
        ).first()
        connection.execute(text("GRANT INSERT ON memory_retrieval_snapshots TO t1d_runtime"))

    rank = service.rank_result
    barrier = Barrier(2)

    def synchronized_rank(inputs: RankingInputs, identity: UUID, cid: UUID) -> RetrievalResult:
        barrier.wait(timeout=10)
        return rank(inputs, identity, cid)

    with monkeypatch.context() as scoped, ThreadPoolExecutor(max_workers=2) as pool:
        scoped.setattr(service, "rank_result", synchronized_rank)
        captures = list(
            pool.map(
                lambda _: service.capture(case.scope, case.principal, request, uuid4()), range(2)
            )
        )
    assert captures[0].snapshot_id != captures[1].snapshot_id
    assert captures[0].result.episodes == captures[1].result.episodes
    monkeypatch.setattr(memory_service, "_RANKING_VERSION", "changed-fixture")
    with pytest.raises(DataError, match="MEMORY_SNAPSHOT_UNAVAILABLE"):
        service.replay(case.scope, case.principal, captures[0].snapshot_id, uuid4())


def test_snapshot_replay_in_fresh_process_after_rebuild(snapshot_case: Case) -> None:
    import json
    import sys

    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    saved = service.capture(
        case.scope,
        case.principal,
        SnapshotCaptureRequest(anchor_meal_id=anchors[-1], retrieval_profile_version="vector-v1"),
        uuid4(),
    )
    service.rebuild(case.scope, case.principal, uuid4())
    code = """
import json
import sys
from uuid import UUID, uuid4
from t1d_api.auth import Principal
from t1d_api.db.session import Database, Scope
from t1d_api.memory_service import MemoryService

details = json.load(sys.stdin)
database = Database(details["url"])
try:
    scope = Scope(*(UUID(value) for value in details["scope"]))
    result = MemoryService(database).replay(
        scope, Principal.model_validate(details["principal"]),
        UUID(details["snapshot"]), uuid4(),
    )
    print(result.model_dump_json())
finally:
    database.close()
"""
    payload = {
        "url": case.database.engine.url.render_as_string(hide_password=False),
        "scope": [str(case.scope.actor_id), str(case.scope.study_id), str(case.scope.patient_id)],
        "principal": case.principal.model_dump(mode="json"),
        "snapshot": str(saved.snapshot_id),
    }
    process = subprocess.run(
        [sys.executable, "-B", "-c", code],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert process.returncode == 0, "Fresh process could not replay the synthetic snapshot"
    from t1d_memory.contracts import SnapshotRetrievalResult

    replay = SnapshotRetrievalResult.model_validate_json(process.stdout)
    assert replay.snapshot_sha256 == saved.snapshot_sha256
    assert replay.result.model_dump(exclude={"audit_reference"}) == saved.result.model_dump(
        exclude={"audit_reference"}
    )


def test_snapshot_quarantined_latest_meal_suppresses_old_projection(snapshot_case: Case) -> None:
    case = snapshot_case
    anchors = seed(case)
    service = MemoryService(case.database)
    service.rebuild(case.scope, case.principal, uuid4())
    request = SnapshotCaptureRequest(anchor_meal_id=anchors[-1])
    initial = service.capture(case.scope, case.principal, request, uuid4())
    with Session(case.admin) as session, session.begin():
        session.add(
            DataSource(
                study_id=case.scope.study_id,
                source_ref="synthetic:fixture",
                source_version="2",
                source_type="model",
                approved=True,
                license_reference="synthetic-marker-only",
            )
        )
    correction = MealInput.model_validate(
        {
            "source_event_ref": "memory-meal-0",
            "event_time": WHEN,
            "provenance": {
                "source_type": "model",
                "source_ref": "synthetic:fixture",
                "source_version": "2",
                "recorded_at": WHEN,
            },
            "revision": 2,
            "supersedes_id": anchors[0],
            "status": "draft",
            "components": [{"food_label": "idli"}],
        }
    )
    case.service.ingest(
        case.scope, case.principal, "meal", [correction], "snapshot-quarantine", uuid4()
    )
    fresh = service.capture(case.scope, case.principal, request, uuid4())
    assert [row.anchor_meal_id for row in fresh.result.episodes] == [anchors[1]]
    replay = service.replay(case.scope, case.principal, initial.snapshot_id, uuid4())
    assert replay.result.episodes == initial.result.episodes


def test_snapshot_rejects_tampered_neo4j_food_edge(snapshot_case: Case) -> None:
    uri = os.environ.get("T1D_TEST_NEO4J_URI")
    if not uri:
        pytest.skip("Run scripts/run_memory_tests.py for actual Neo4j qualification")
    case = snapshot_case
    container = os.environ.get("T1D_TEST_NEO4J_CONTAINER")
    if container:
        assert re.fullmatch(r"t1d-memory-tests-[a-f0-9]{12}", container)
        endpoint = subprocess.check_output(
            ["docker", "port", container, "7687/tcp"],
            text=True,
            timeout=10,
        ).strip()
        assert re.fullmatch(r"127[.]0[.]0[.]1:[0-9]+", endpoint)
        uri = f"bolt://{endpoint}"
    graph = Neo4jIndex(uri, "neo4j", os.environ["T1D_TEST_NEO4J_PASSWORD"])
    try:
        anchors = seed(case)
        service = MemoryService(case.database, graph)
        service.rebuild(case.scope, case.principal, uuid4())
        request = SnapshotCaptureRequest(
            anchor_meal_id=anchors[-1],
            retrieval_profile_version="hybrid-v1",
        )
        saved = service.capture(case.scope, case.principal, request, uuid4())
        with graph.driver.session(database="neo4j") as session:
            changed = session.run(
                "MATCH (e:T1DMemoryEpisode {study:$study,patient:$patient,id:$id})"
                "-[r:T1D_CONTAINS]->() DELETE r RETURN count(r) AS changed",
                study=str(case.scope.study_id),
                patient=str(case.scope.patient_id),
                id=str(saved.result.episodes[0].episode_id),
            ).single(strict=True)
            assert changed["changed"] > 0
        with pytest.raises(DataError, match="MEMORY_PROJECTION_INCONSISTENT"):
            service.capture(case.scope, case.principal, request, uuid4())
        replay = service.replay(case.scope, case.principal, saved.snapshot_id, uuid4())
        assert replay.result.episodes == saved.result.episodes
        service.rebuild(case.scope, case.principal, uuid4())
        assert service.capture(case.scope, case.principal, request, uuid4()).result.episodes
    finally:
        graph.close()
