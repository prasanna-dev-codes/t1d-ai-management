"""Explicit integration target for scripts/run_memory_tests.py with a disposable case database."""

from multiprocessing import get_context
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from integration.conftest import Case
from integration.conftest import case as case
from integration.test_events import cgm
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.data.errors import DataError
from t1d_api.data.service import DataService
from t1d_api.db.models import CGMReading, EventRevision, IngestionBatch, OutboxEvent
from t1d_api.db.session import Database

pytestmark = pytest.mark.integration


def test_connection_interrupted_before_commit_retries_after_fresh_pool(case: Case):
    url = case.database.engine.url
    assert url.database and url.database.startswith("t1d_test_") and url.host == "127.0.0.1"

    def counts():
        with Session(case.admin) as session:
            return tuple(
                session.scalar(select(func.count()).select_from(model))
                for model in (CGMReading, EventRevision, IngestionBatch, OutboxEvent)
            )

    def lose_connection(session, response):
        assert response["accepted"] == 1
        session.flush()
        session.connection().invalidate()
        session.execute(text("SELECT 1"))

    key = "authored-interrupted-commit"
    with pytest.raises(DataError, match="DATABASE_UNAVAILABLE") as unavailable:
        case.service.ingest(
            case.scope, case.principal, "cgm", [cgm()], key, uuid4(), on_commit=lose_connection
        )
    assert unavailable.value.status == 503
    assert counts() == (0, 0, 0, 0)
    receipt = case.service.ingest(case.scope, case.principal, "cgm", [cgm()], key, uuid4())
    assert counts() == (1, 1, 1, 1)
    restarted = Database(url.render_as_string(hide_password=False))
    try:
        replayed = DataService(restarted).ingest(
            case.scope, case.principal, "cgm", [cgm()], key, uuid4()
        )
        assert receipt == replayed and counts() == (1, 1, 1, 1)
    finally:
        restarted.close()


def post_fixture_from_fresh_application(url, scope, principal, sender):
    """Only invoked by the disposable case below, with a private pipe."""
    database = Database(url)
    try:
        assert database.engine.url.host == "127.0.0.1"
        assert database.engine.url.database.startswith("t1d_test_")
        app = create_app(Settings(environment="test"), database=database)

        class Auth:
            async def authenticate(self, request: object) -> Principal:
                return principal

        app.dependency_overrides[get_authenticator] = Auth
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/patients/{scope.patient_id}/cgm-readings",
                json={"readings": [cgm().model_dump(mode="json")]},
                headers={"X-Study-ID": str(scope.study_id), "Idempotency-Key": "restart-probe"},
            )
            assert response.status_code == 201
            sender.send(response.json())
    finally:
        sender.close()
        database.close()


def test_retry_after_application_process_exit_returns_persisted_receipt(case: Case):
    # Independent spawned interpreters each construct and tear down the full ASGI app.
    ctx = get_context("spawn")
    receipts = []
    for _ in range(2):
        receiver, sender = ctx.Pipe(duplex=False)
        worker = ctx.Process(
            target=post_fixture_from_fresh_application,
            args=(
                case.database.engine.url.render_as_string(hide_password=False),
                case.scope,
                case.principal,
                sender,
            ),
        )
        try:
            worker.start()
            sender.close()
            assert receiver.poll(30), "Disposable application did not complete its request in time"
            receipts.append(receiver.recv())
            worker.join(10)
            assert worker.exitcode == 0
        finally:
            receiver.close()
            sender.close()
            if worker.is_alive():
                worker.terminate()
                worker.join(5)
            worker.close()
    assert receipts[0] == receipts[1] and receipts[0]["accepted"] == 1
    with Session(case.admin) as session:
        for model in (CGMReading, EventRevision, IngestionBatch, OutboxEvent):
            assert session.scalar(select(func.count()).select_from(model)) == 1
