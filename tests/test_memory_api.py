"""Transport and auth-denial checks; positive real-service tests are integration-only."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from t1d_api import memory_service
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.db.session import Scope
from t1d_api.memory_snapshots import RankingInputs
from t1d_memory.contracts import RetrievalRequest, SnapshotCaptureRequest
from t1d_memory.episodes import build_episodes, foods_and_nutrients
from t1d_memory.synthetic import PATIENT, STUDY, cohort, meal


def test_memory_default_authentication_stays_closed() -> None:
    with TestClient(
        create_app(Settings(environment="test"), enable_synthetic_memory=True)
    ) as client:
        for path, body in (
            ("memory/rebuild", {}),
            ("memory/snapshots", {"anchor_meal_id": str(uuid4())}),
            (f"memory/snapshots/{uuid4()}/replay", None),
            (
                "historical-retrievals",
                {"input_cutoff": datetime.now(UTC).isoformat(), "anchor_meal_id": str(uuid4())},
            ),
        ):
            response = client.post(
                f"/api/v1/patients/{uuid4()}/{path}",
                headers={"X-Study-ID": str(uuid4())},
                json=body,
            )
            assert response.status_code == 401


def test_memory_authenticated_missing_database_is_unavailable() -> None:
    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return Principal(
                subject_id=uuid4(),
                roles=frozenset({Role.RESEARCHER}),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )

    app = create_app(Settings(environment="test"), enable_synthetic_memory=True)
    app.dependency_overrides[get_authenticator] = Auth
    with TestClient(app) as client:
        response = client.post(
            f"/api/v1/patients/{uuid4()}/memory/rebuild",
            headers={"X-Study-ID": str(uuid4())},
            json={},
        )
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


@pytest.mark.parametrize(
    "uri",
    [
        "bolt://external.example:7687",
        "http://localhost:7474",
        "bolt://user:password@localhost:7687",
        "bolt://localhost:7687/path",
    ],
)
def test_memory_graph_configuration_stays_local(uri: str) -> None:
    with pytest.raises(ValidationError):
        Settings(memory_neo4j_uri=uri, memory_neo4j_user="test", memory_neo4j_password="test")  # type: ignore[arg-type]


@pytest.mark.parametrize("removed", [None, "query", "history"])
def test_retrieval_withholds_changed_query_meal_or_history(
    monkeypatch: pytest.MonkeyPatch, removed: str | None
) -> None:
    anchor = meal(4)
    events = [*cohort(4), anchor]
    stored, _ = build_episodes(events, anchor.event_time, STUDY, PATIENT)
    final = events[:-1] if removed == "query" else [anchor] if removed == "history" else events
    final = [event.model_copy(deep=True) for event in final]
    reads = MagicMock(side_effect=[events, final])
    builds = MagicMock(wraps=build_episodes)
    auth = MagicMock()
    lock_evidence = MagicMock()
    monkeypatch.setattr(memory_service, "lock_memory_evidence", lock_evidence)
    monkeypatch.setattr(memory_service, "episode_canonical_events", reads)
    monkeypatch.setattr(memory_service, "build_episodes", builds)
    monkeypatch.setattr(memory_service, "authorize", auth)
    monkeypatch.setattr(memory_service, "load_episodes", MagicMock(return_value=(stored, None)))
    monkeypatch.setattr(memory_service, "audit", MagicMock())
    monkeypatch.setattr(memory_service, "failure_audit", MagicMock())
    actor = uuid4()
    principal = Principal(
        subject_id=actor,
        roles=frozenset({Role.RESEARCHER}),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    service = memory_service.MemoryService(MagicMock())
    scope = Scope(actor, STUDY, PATIENT)
    query = RetrievalRequest(input_cutoff=anchor.event_time, anchor_meal_id=anchor.id)
    if removed is not None:
        with pytest.raises(DataError) as exc:
            service.retrieve(scope, principal, query, uuid4())
        assert exc.value.code == "MEMORY_SNAPSHOT_CHANGED"
    else:
        assert service.retrieve(scope, principal, query, uuid4()).status == "evidence"
        assert auth.call_count == 2
    assert lock_evidence.call_count == 1
    assert lock_evidence.call_args.args[2] == [event.id for event in events]
    assert reads.call_count == 2
    assert builds.call_count == 1


def test_memory_and_future_routes_absent_by_default() -> None:
    for settings in (Settings(), Settings(environment="test")):
        with TestClient(create_app(settings)) as client:
            for path in (
                "memory/rebuild",
                "historical-retrievals",
                "memory/snapshots",
                f"memory/snapshots/{uuid4()}/replay",
                "forecasts",
                "simulations",
            ):
                response = client.post(f"/api/v1/patients/{uuid4()}/{path}", json={})
                assert response.status_code == 404
    with pytest.raises(ValueError, match="requires the test environment"):
        create_app(Settings(), enable_synthetic_memory=True)


def test_snapshot_capture_requires_server_cutoff() -> None:
    with pytest.raises(ValidationError):
        SnapshotCaptureRequest.model_validate(
            {"anchor_meal_id": str(uuid4()), "input_cutoff": datetime.now(UTC).isoformat()}
        )


def test_snapshot_scores_reject_projection_disagreement() -> None:
    anchor = meal(1)
    content = foods_and_nutrients(anchor)
    assert content is not None
    foods, nutrients = content
    episodes, _ = build_episodes(cohort(1), anchor.event_time, STUDY, PATIENT)
    (episode,) = episodes
    key = str(episode.id)
    inputs = RankingInputs(
        query=RetrievalRequest(
            input_cutoff=anchor.event_time,
            anchor_meal_id=anchor.id,
            retrieval_profile_version="hybrid-v1",
        ),
        foods=foods,
        nutrients=nutrients,
        candidates=episodes,
        vectors={key: 1.0},
        graphs={key: 1.0},
        watermark=anchor.event_time,
    )
    memory_service.MemoryService.verify_scores(inputs)
    for changes in ({"vectors": {key: 0.8}}, {"graphs": {key: 0.8}}):
        with pytest.raises(DataError) as rejected:
            memory_service.MemoryService.verify_scores(inputs.model_copy(update=changes))
        assert rejected.value.code == "MEMORY_PROJECTION_INCONSISTENT"


def test_snapshot_ttl_settings() -> None:
    assert Settings().memory_snapshot_ttl_seconds == 86400
    assert Settings(memory_snapshot_ttl_seconds=60).memory_snapshot_ttl_seconds == 60
    with pytest.raises(ValidationError):
        Settings(memory_snapshot_ttl_seconds=0)
    with pytest.raises(ValidationError):
        Settings(memory_snapshot_ttl_seconds=86401)
