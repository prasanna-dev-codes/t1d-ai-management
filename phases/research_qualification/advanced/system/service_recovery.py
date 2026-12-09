"""Explicit integration target for scripts/run_memory_tests.py with a disposable case database."""

from uuid import uuid4

import pytest
from integration.conftest import Case
from integration.conftest import case as case
from integration.test_events import cgm
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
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
