"""Actual persisted expanded application records using one disposable patient scope."""

from datetime import UTC, datetime, timedelta
from typing import Any, Never
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.db.models import ConsentRecord

from .conftest import Case

pytestmark = pytest.mark.integration
CSV = (
    "measured_at,recorded_at,value,unit\n"
    "2020-01-01T12:00:00Z,2020-01-01T12:01:00Z,105,mg/dL\n"
    "2020-01-01T12:00:00Z,2020-01-01T12:01:00Z,105,mg/dL\n"
    "2020-11-01T01:30:00,2020-11-01T01:31:00,100,mg/dL\n"
)
NOW = "2020-01-02T12:00:00Z"


def seed_catalogue(client: TestClient, base: str, headers: dict[str, str]) -> dict[str, Any]:
    def save(kind: str, body: dict[str, Any]) -> dict[str, Any]:
        result = client.post(
            f"{base}/records/{kind}",
            headers=headers | {"Idempotency-Key": str(uuid4())},
            json=body,
        )
        assert result.status_code == 201, result.text
        return dict(result.json())

    foods = []
    for index in (1, 2):
        food = save(
            "food",
            {
                "identity": f"synthetic-bowl-{index}",
                "name": f"Synthetic bowl {index}",
                "aliases": ["bowl"],
                "locale": "en-IN",
                "preparation": "steamed",
                "ingredient_scope": "fixture recipe",
                "source": "synthetic:catalogue",
                "review": "approved",
            },
        )
        reference = save(
            "reference",
            {
                "identity": f"synthetic-reference-{index}",
                "food_revision": food["id"],
                "publisher": "Synthetic publisher",
                "release": "1",
                "item": f"item-{index}",
                "source": "synthetic:catalogue",
                "usage_basis": "synthetic engineering only",
                "preparation": "steamed",
                "basis_g": "100",
                "review": "approved",
                "nutrients": [
                    {"nutrient": key, "value": value}
                    for key, value in {
                        "carbohydrate_g": "20",
                        "protein_g": "5",
                        "fat_g": "2",
                        "energy_kcal": "120",
                    }.items()
                ],
            },
        )
        foods.append((food, reference))
    product = save(
        "product",
        {
            "identity": "synthetic-pen",
            "brand": "Synthetic pen",
            "ingredient": "fictional",
            "formulation": "fixture",
            "market": "synthetic",
            "presentation": "pen",
            "label_evidence": "synthetic:label",
            "review": "approved",
            "available_from": NOW,
        },
    )
    profile = save(
        "profile",
        {
            "identity": "synthetic-profile",
            "effective_from": NOW,
            "evidence": "synthetic:note",
            "status": "pending",
            "settings": [],
            "unavailable_reason": "approval_pending",
        },
    )
    return {"foods": foods, "product": product, "profile": profile}


def test_milestone_d_persisted_workflow(case: Case) -> None:
    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    history = f"/api/v1/patients/{case.scope.patient_id}"
    with TestClient(app) as client:
        assert (
            client.get(
                f"/api/v2/patients/{case.foreign_patient}/milestone-d/records/product",
                headers=headers,
            ).status_code
            == 404
        )
        seeds = seed_catalogue(client, base, headers)
        upload = {"device": "meter", "csv": CSV}
        response = client.post(
            f"{base}/imports/preview", headers=headers | {"Idempotency-Key": "p"}, json=upload
        )
        assert response.status_code == 201, response.text
        preview = response.json()
        assert [row["status"] for row in preview["rows"]] == [
            "accepted",
            "duplicate",
            "quarantined",
        ]
        with case.admin.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM cgm_readings")).scalar_one() == 0
        commit = {"preview_id": preview["id"], "sha256": preview["sha256"], "accepted_rows": [1]}
        with case.admin.begin() as connection:
            connection.execute(text("REVOKE INSERT ON audit_events FROM t1d_runtime"))
        denied_commit = client.post(
            f"{base}/imports/commit",
            headers=headers | {"Idempotency-Key": "failed-audit"},
            json=commit,
        )
        assert denied_commit.status_code == 503
        with case.admin.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM cgm_readings")).scalar_one() == 0
            assert (
                connection.execute(
                    text("SELECT count(*) FROM patient_extensions WHERE kind='cgm_commit'")
                ).scalar_one()
                == 0
            )
            connection.execute(text("GRANT INSERT ON audit_events TO t1d_runtime"))

        first = client.post(
            f"{base}/imports/commit", headers=headers | {"Idempotency-Key": "c"}, json=commit
        )
        assert first.status_code == 201, first.text
        assert (
            client.post(
                f"{base}/imports/commit", headers=headers | {"Idempotency-Key": "c"}, json=commit
            ).json()
            == first.json()
        )
        assert (
            client.post(
                f"{base}/imports/preview", headers=headers | {"Idempotency-Key": "p"}, json=upload
            ).json()
            == preview
        )
        overlap = client.post(
            f"{base}/imports/preview", headers=headers | {"Idempotency-Key": "p2"}, json=upload
        )
        assert overlap.json()["rows"][0]["status"] == "duplicate"
        conflict = client.post(
            f"{base}/imports/preview",
            headers=headers | {"Idempotency-Key": "p3"},
            json={"device": "meter", "csv": CSV.replace("105", "106")},
        )
        assert conflict.json()["rows"][0]["status"] == "conflict"
        with case.admin.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM cgm_readings")).scalar_one() == 1
        assert len(client.get(f"{base}/imports", headers=headers).json()["records"]) == 1
        meal: dict[str, Any] = {
            "identity": "fixture-meal",
            "event_time": NOW,
            "recorded_at": NOW,
            "components": [
                {
                    "food_revision": food["id"],
                    "reference_revision": reference["id"],
                    "grams": "125",
                    "measured_at": NOW,
                    "source": "synthetic:scale",
                }
                for food, reference in seeds["foods"]
            ],
        }
        calc = client.post(f"{base}/meals/preview", headers=headers, json=meal)
        assert calc.status_code == 200, calc.text
        assert calc.json()["totals"][0]["value"] == "50.000"
        report = client.post(
            f"{base}/meals/confirm",
            headers=headers | {"Idempotency-Key": "meal"},
            json=meal | {"reviewed": True},
        )
        assert report.status_code == 201, report.text
        meal["components"][0]["grams"] = "100"
        correction = meal | {
            "reviewed": True,
            "revision": 2,
            "predecessor": report.json()["meal_ids"][0],
            "correction_reason": "reweighed",
        }
        revised = client.post(
            f"{base}/meals/confirm", headers=headers | {"Idempotency-Key": "meal2"}, json=correction
        )
        assert revised.status_code == 201, revised.text
        v1 = client.get(
            f"{history}/meals", headers=headers, params={"cutoff": datetime.now(UTC).isoformat()}
        )
        assert v1.json()["records"][0]["revision"] == 2
        product = seeds["product"]["id"]
        for kind in ("reported_actual", "planned"):
            result = client.post(
                f"{base}/records/delivery",
                headers=headers | {"Idempotency-Key": kind},
                json={
                    "identity": kind,
                    "event_kind": kind,
                    "product_revision": product,
                    "event_time": NOW,
                    "source": "synthetic:reported",
                    "missing_reason": "unknown",
                },
            )
            assert result.status_code == 201, result.text
        cancellation = client.post(
            f"{base}/records/delivery",
            headers=headers | {"Idempotency-Key": "cancel"},
            json={
                "identity": "cancel",
                "event_kind": "cancelled",
                "product_revision": product,
                "event_time": NOW,
                "source": "synthetic:reported",
                "missing_reason": "not_reported",
                "plan_revision": result.json()["id"],
            },
        )
        assert cancellation.status_code == 201, cancellation.text
        assert cancellation.json()["payload"]["quantity"] is None
        for kind in ("activity", "sleep"):
            observation = client.post(
                f"{base}/records/context",
                headers=headers | {"Idempotency-Key": kind},
                json={
                    "identity": kind,
                    "context_kind": kind,
                    "started_at": NOW,
                    "completion": "partial",
                    "source": "synthetic:reported",
                },
            )
            assert observation.status_code == 201, observation.text
        assert (
            client.get(f"{base}/records/profile", headers=headers).json()["records"][0]["payload"][
                "status"
            ]
            == "pending"
        )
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
        assert client.get(f"{base}/records/food", headers=headers).status_code == 404


def test_milestone_d_confirmed_meal_and_import_feed_memory_snapshot(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(
        Settings(environment="test", enable_milestone_d=True),
        enable_synthetic_memory=True,
        database=case.database,
    )
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    memory = f"/api/v1/patients/{case.scope.patient_id}/memory"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    start = datetime.fromisoformat(NOW)
    with TestClient(app) as client:
        catalogue = seed_catalogue(client, base, headers)
        food, reference = catalogue["foods"][0]
        meal_ids = []
        for offset in (0, 4, 8):
            when = (start + timedelta(hours=offset)).isoformat()
            confirmation = client.post(
                f"{base}/meals/confirm",
                headers=headers | {"Idempotency-Key": f"memory-meal-{offset}"},
                json={
                    "identity": f"memory-meal-{offset}",
                    "event_time": when,
                    "recorded_at": when,
                    "reviewed": True,
                    "components": [
                        {
                            "food_revision": food["id"],
                            "reference_revision": reference["id"],
                            "grams": "100",
                            "measured_at": when,
                            "source": "synthetic:scale",
                        }
                    ],
                },
            )
            assert confirmation.status_code == 201, confirmation.text
            meal_ids.append(confirmation.json()["meal_ids"][0])

        csv_rows = ["measured_at,recorded_at,value,unit"]
        for offset, minutes in ((0, range(0, 121, 5)), (4, range(0, 16, 15))):
            for minute in minutes:
                at = (start + timedelta(hours=offset, minutes=minute)).isoformat()
                csv_rows.append(f"{at},{at},{100 + minute // 5},mg/dL")
        preview_response = client.post(
            f"{base}/imports/preview",
            headers=headers | {"Idempotency-Key": "memory-preview"},
            json={"device": "synthetic-meter", "csv": "\n".join(csv_rows)},
        )
        assert preview_response.status_code == 201, preview_response.text
        preview = preview_response.json()
        assert [row["status"] for row in preview["rows"]] == ["accepted"] * 27
        receipt = client.post(
            f"{base}/imports/commit",
            headers=headers | {"Idempotency-Key": "memory-commit"},
            json={
                "preview_id": preview["id"],
                "sha256": preview["sha256"],
                "accepted_rows": list(range(1, 28)),
            },
        )
        assert receipt.status_code == 201, receipt.text
        assert receipt.json()["accepted"] == 27
        assert client.post(f"{memory}/rebuild", headers=headers, json={}).status_code == 200
        captured = client.post(
            f"{memory}/snapshots", headers=headers, json={"anchor_meal_id": meal_ids[-1]}
        )
        assert captured.status_code == 200, captured.text
        snapshot = captured.json()
        assert snapshot["anchor_meal_revision_id"] == meal_ids[-1]
        assert snapshot["result"]["status"] == "evidence"
        [episode] = snapshot["result"]["episodes"]
        assert episode["anchor_meal_id"] == meal_ids[0]
        assert meal_ids[0] in episode["source_revision_refs"]
        assert len(episode["source_revision_refs"]) == 26
        assert episode["response"]["samples"] == 25
        assert episode["response"]["observed_span_fraction"] == 1.0
        assert episode["response"]["maximum_gap_minutes"] == 5.0
        verify_bound_extension_replay(
            case,
            client,
            base,
            memory,
            headers,
            catalogue["product"]["id"],
            snapshot,
            start,
            monkeypatch,
        )


def verify_bound_extension_replay(
    case: Case,
    client: TestClient,
    base: str,
    memory: str,
    headers: dict[str, str],
    product: str,
    legacy: dict[str, Any],
    start: datetime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with case.admin.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO data_sources (study_id,source_ref,source_version,source_type,"
                "approved,license_reference) VALUES (:study,'synthetic:fixture','2','synthetic',"
                "true,'synthetic-qualification')"
            ),
            {"study": case.scope.study_id},
        )
    snapshot_route = f"{memory}/snapshots"
    query = {"anchor_meal_id": legacy["anchor_meal_revision_id"]}
    event_time = (start + timedelta(minutes=30)).isoformat()
    insulin = {
        "identity": "phase05-delivery",
        "event_kind": "reported_actual",
        "product_revision": product,
        "event_time": event_time,
        "source": "synthetic:fixture",
        "source_version": "2",
        "missing_reason": "unknown",
    }
    unavailable = client.post(
        f"{base}/records/delivery",
        headers=headers | {"Idempotency-Key": "unregistered-version"},
        json=insulin | {"source_version": "not-registered"},
    )
    assert unavailable.status_code == 422
    delivered = client.post(
        f"{base}/records/delivery", headers=headers | {"Idempotency-Key": "known"}, json=insulin
    )
    assert delivered.status_code == 201, delivered.text
    unlinked = client.post(
        f"{base}/records/delivery",
        headers=headers | {"Idempotency-Key": "unlinked"},
        json=insulin | {"identity": "unlinked-delivery", "source_version": None},
    )
    assert unlinked.status_code == 201, unlinked.text
    sleep = {
        "identity": "phase05-sleep",
        "context_kind": "sleep",
        "started_at": event_time,
        "completion": "partial",
        "source": "synthetic:fixture",
        "source_version": "2",
    }
    context = client.post(
        f"{base}/records/context",
        headers=headers | {"Idempotency-Key": "sleep"},
        json=sleep,
    )
    assert context.status_code == 201, context.text
    delivery_id = delivered.json()["id"]
    context_id = context.json()["id"]

    capture = client.post(snapshot_route, headers=headers, json=query)
    assert capture.status_code == 200, capture.text
    saved = capture.json()
    added = {delivery_id, context_id}
    assert added <= set(saved["result"]["episodes"][0]["source_revision_refs"])
    assert unlinked.json()["id"] not in saved["result"]["episodes"][0]["source_revision_refs"]
    with case.admin.connect() as connection:
        manifest = connection.execute(
            text("SELECT manifest FROM memory_retrieval_snapshots WHERE id=:id"),
            {"id": saved["snapshot_id"]},
        ).scalar_one()
    assert manifest["version"] == "memory-snapshot-v2"
    assert {entry["revision_id"] for entry in manifest["extension_refs"]} == added
    assert {entry["source_version"] for entry in manifest["extension_refs"]} == {"2"}
    assert {entry["classification"] for entry in manifest["extension_refs"]} == {
        "delivered",
        "patient_context",
    }

    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from threading import Event
    from time import sleep as wait_poll

    from t1d_api import memory_service
    from t1d_api.data.service import audit as original_audit

    reached, finish = Event(), Event()
    writer_pids: Queue[int] = Queue()

    def pause_audit(*args: Any, **kwargs: Any) -> None:
        reached.set()
        assert finish.wait(5)
        original_audit(*args, **kwargs)

    def approval(approved: bool, source_version: str) -> None:
        with case.admin.begin() as connection:
            if not approved:
                writer_pids.put(connection.execute(text("SELECT pg_backend_pid()")).scalar_one())
            connection.execute(
                text(
                    "UPDATE data_sources SET approved=:approved WHERE study_id=:study "
                    "AND source_ref='synthetic:fixture' AND source_version=:version"
                ),
                {"approved": approved, "study": case.scope.study_id, "version": source_version},
            )

    for current, version in ((legacy, "1"), (saved, "2")):
        target = f"{snapshot_route}/{current['snapshot_id']}/replay"
        reached.clear()
        finish.clear()
        # Withdrawal committed first denies the frozen evidence.
        approval(False, version)
        assert client.post(target, headers=headers).status_code == 503
        approval(True, version)
        writer_pids.get_nowait()

        with monkeypatch.context() as probe:
            probe.setattr(memory_service, "audit", pause_audit)
            with ThreadPoolExecutor(max_workers=2) as workers:
                replay_probe = workers.submit(client.post, target, headers=headers)
                try:
                    assert reached.wait(5)
                    writer = workers.submit(approval, False, version)
                    writer_pid = writer_pids.get(timeout=5)
                    with case.admin.connect() as connection:
                        for _ in range(100):
                            if connection.execute(
                                text("SELECT cardinality(pg_blocking_pids(:pid))"),
                                {"pid": writer_pid},
                            ).scalar_one():
                                break
                            wait_poll(0.02)
                        else:
                            pytest.fail("Source withdrawal did not block on the protected release")
                finally:
                    finish.set()
                assert replay_probe.result(timeout=5).status_code == 200
                writer.result(timeout=5)
        assert client.post(target, headers=headers).status_code == 503
        approval(True, version)

    corrected = client.post(
        f"{base}/records/context",
        headers=headers | {"Idempotency-Key": "unlinked-correction"},
        json=sleep | {"predecessor": context_id, "source_version": None},
    )
    assert corrected.status_code == 201, corrected.text
    legacy_replay = client.post(f"{snapshot_route}/{legacy['snapshot_id']}/replay", headers=headers)
    assert legacy_replay.status_code == 200, legacy_replay.text
    assert legacy_replay.json()["snapshot_sha256"] == legacy["snapshot_sha256"]
    assert legacy_replay.json()["result"]["episodes"] == legacy["result"]["episodes"]
    replay_url = f"{snapshot_route}/{saved['snapshot_id']}/replay"
    replay = client.post(replay_url, headers=headers)
    assert replay.status_code == 200, replay.text
    assert replay.json()["snapshot_sha256"] == saved["snapshot_sha256"]
    assert replay.json()["result"]["episodes"] == saved["result"]["episodes"]
    fresh = client.post(snapshot_route, headers=headers, json=query)
    assert fresh.status_code == 200, fresh.text
    fresh_refs = set(fresh.json()["result"]["episodes"][0]["source_revision_refs"])
    assert delivery_id in fresh_refs
    assert {context_id, corrected.json()["id"]}.isdisjoint(fresh_refs)
    foreign_replay = replay_url.replace(str(case.scope.patient_id), str(case.foreign_patient))
    assert client.post(foreign_replay, headers=headers).status_code == 404

    with case.admin.begin() as connection:
        connection.execute(text("REVOKE INSERT ON audit_events FROM t1d_runtime"))
    try:
        assert client.post(replay_url, headers=headers).status_code == 503
    finally:
        with case.admin.begin() as connection:
            connection.execute(text("GRANT INSERT ON audit_events TO t1d_runtime"))

    fresh_id = fresh.json()["snapshot_id"]
    with case.admin.begin() as connection:
        connection.execute(
            text("ALTER TABLE memory_retrieval_snapshots DISABLE TRIGGER immutable_memory_snapshot")
        )
        connection.execute(
            text(
                "UPDATE memory_retrieval_snapshots "
                "SET manifest=jsonb_set(manifest,'{extension_refs,0,source_version}',"
                "to_jsonb(CAST('1' AS text))) WHERE id=:snapshot"
            ),
            {"snapshot": fresh_id},
        )
        connection.execute(
            text("ALTER TABLE memory_retrieval_snapshots ENABLE TRIGGER immutable_memory_snapshot")
        )
    assert client.post(f"{snapshot_route}/{fresh_id}/replay", headers=headers).status_code == 503

    with case.admin.begin() as connection:
        connection.execute(
            text(
                "UPDATE data_sources SET approved=false WHERE study_id=:study "
                "AND source_ref='synthetic:fixture' AND source_version='2'"
            ),
            {"study": case.scope.study_id},
        )
    assert client.post(replay_url, headers=headers).status_code == 503
    assert (
        client.post(f"{snapshot_route}/{legacy['snapshot_id']}/replay", headers=headers).status_code
        == 200
    )

    from concurrent.futures import TimeoutError

    from sqlalchemy.orm import Session
    from t1d_api.db.models import ConsentRecord

    approval(True, "2")
    consent_version = 1

    def set_consent(version: int, status: str) -> None:
        with Session(case.admin) as session, session.begin():
            session.add(
                ConsentRecord(
                    study_id=case.scope.study_id,
                    patient_id=case.scope.patient_id,
                    version=version,
                    status=status,
                    effective_at=datetime.now(UTC),
                    actor_id=case.scope.actor_id,
                    synthetic=True,
                )
            )

    writer_started = Event()

    def revoke(version: int) -> None:
        writer_started.set()
        set_consent(version, "revoked")

    for current in (legacy, saved):
        target = f"{snapshot_route}/{current['snapshot_id']}/replay"
        consent_version += 1
        set_consent(consent_version, "revoked")
        assert client.post(target, headers=headers).status_code == 404
        consent_version += 1
        set_consent(consent_version, "granted")
        reached.clear()
        finish.clear()
        writer_started.clear()

        consent_version += 1
        with monkeypatch.context() as probe:
            probe.setattr(memory_service, "audit", pause_audit)
            with ThreadPoolExecutor(max_workers=2) as workers:
                replay_probe = workers.submit(client.post, target, headers=headers)
                try:
                    assert reached.wait(5)
                    writer = workers.submit(revoke, consent_version)
                    assert writer_started.wait(5)
                    with pytest.raises(TimeoutError):
                        writer.result(timeout=0.2)
                finally:
                    finish.set()
                assert replay_probe.result(timeout=5).status_code == 200
                writer.result(timeout=5)
        assert client.post(target, headers=headers).status_code == 404
        consent_version += 1
        set_consent(consent_version, "granted")


def test_profile_independent_clinician_and_reference_withdrawal(case: Case) -> None:
    from fastapi import Request
    from t1d_api.contracts import Role
    from t1d_api.db.models import AccessGrant

    reviewer = case.principal.model_copy(
        update={"subject_id": uuid4(), "roles": frozenset({Role.CLINICIAN})}
    )
    with Session(case.admin) as session, session.begin():
        session.add(
            AccessGrant(
                study_id=case.scope.study_id,
                patient_id=case.scope.patient_id,
                actor_id=reviewer.subject_id,
                can_read=True,
                can_write=True,
                valid_until=case.principal.expires_at,
                approved_by=case.scope.actor_id,
                revoked=False,
            )
        )

    class Auth:
        async def authenticate(self, request: Request) -> Principal:
            if request.headers.get("authorization") == "Bearer synthetic-review":
                return reviewer
            if request.headers.get("authorization") == "Bearer synthetic-revoker":
                return case.principal.model_copy(update={"roles": frozenset({Role.CLINICIAN})})
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client:
        seeds = seed_catalogue(client, base, headers)
        draft = {
            "identity": "reviewed-fixture",
            "effective_from": NOW,
            "evidence": "synthetic:notes",
            "settings": [{"name": "fictional-parameter", "value": "1", "unit": "fixture-unit"}],
            "status": "pending",
            "unavailable_reason": "approval_pending",
        }
        endpoint = f"{base}/records/profile"
        created = client.post(endpoint, headers=headers | {"Idempotency-Key": "draft"}, json=draft)
        assert created.status_code == 201
        resolver = f"{base}/settings/resolution"
        params = {"name": "fictional-parameter", "effective_at": NOW}
        assert (
            client.get(resolver, headers=headers, params=params).json()["reason"]
            == "pending_review"
        )
        review = draft | {
            "predecessor": created.json()["id"],
            "status": "approved",
            "unavailable_reason": None,
        }
        assert (
            client.post(
                endpoint, headers=headers | {"Idempotency-Key": "unauthorized"}, json=review
            ).status_code
            == 404
        )
        clinician = headers | {"Authorization": "Bearer synthetic-review"}
        assert (
            client.post(
                endpoint,
                headers=clinician | {"Idempotency-Key": "changed"},
                json=review | {"effective_from": "2021-01-01T00:00:00Z"},
            ).status_code
            == 422
        )
        approved = client.post(
            endpoint, headers=clinician | {"Idempotency-Key": "approved"}, json=review
        )
        assert approved.status_code == 201, approved.text
        assert approved.json()["revision"] == 2
        resolved = client.get(resolver, headers=headers, params=params).json()
        assert resolved["revision_id"] == approved.json()["id"] and resolved["value"] == "1"
        assert (
            client.get(
                resolver, headers=headers, params=params | {"historical_cutoff": NOW}
            ).json()["reason"]
            == "unverified_historical_visibility"
        )
        assert (
            client.get(
                resolver, headers=headers, params=params | {"effective_at": "2019-01-01T12:00:00Z"}
            ).json()["reason"]
            == "missing"
        )
        assert (
            client.get(
                f"/api/v2/patients/{case.foreign_patient}/milestone-d/settings/resolution",
                headers=headers,
                params=params,
            ).status_code
            == 404
        )
        revoked = client.post(
            endpoint,
            headers=headers
            | {"Authorization": "Bearer synthetic-revoker", "Idempotency-Key": "revoked-settings"},
            json=review
            | {
                "status": "revoked",
                "unavailable_reason": "revoked",
                "predecessor": approved.json()["id"],
            },
        )
        assert revoked.status_code == 201, revoked.text
        assert client.get(resolver, headers=headers, params=params).json()["reason"] == "revoked"
        other = client.post(
            endpoint,
            headers=headers | {"Idempotency-Key": "overlap"},
            json=draft | {"identity": "overlapping-setting"},
        )
        assert other.status_code == 201
        assert client.get(resolver, headers=headers, params=params).json()["reason"] == "overlap"

        food, ref = seeds["foods"][0]
        withdrawn = client.post(
            f"{base}/records/reference",
            headers=headers | {"Idempotency-Key": "withdrawn"},
            json=ref["payload"] | {"predecessor": ref["id"], "review": "withdrawn"},
        )
        assert withdrawn.status_code == 201, withdrawn.text
        components = [
            {
                "food_revision": food["id"],
                "reference_revision": ref["id"],
                "grams": "100",
                "measured_at": NOW,
                "source": "synthetic:scale",
            },
        ]
        preview = client.post(
            f"{base}/meals/preview",
            headers=headers,
            json={
                "identity": "stale-meal",
                "event_time": NOW,
                "recorded_at": NOW,
                "components": components,
            },
        )
        assert preview.status_code == 409
        rows = client.get(f"{base}/records/reference", headers=headers).json()["records"]
        assert {x["id"] for x in rows} >= {ref["id"], withdrawn.json()["id"]}


def test_profile_resolution_serializes_after_uncommitted_revision(case: Case) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from time import monotonic, sleep

    from t1d_api.milestone_d.settings_resolution import lock_records
    from t1d_api.milestone_d.store import append, check_scope

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    endpoint = f"/api/v2/patients/{case.scope.patient_id}/milestone-d/settings/resolution"
    params = {"name": "fixture", "effective_at": NOW}
    headers = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        assert client.get(endpoint, params=params, headers=headers).json()["reason"] == "missing"
        with case.database.sessions.begin() as writer:
            check_scope(writer, case.scope, case.principal, write=True)
            lock_records(writer, case.scope, "profile")
            append(
                writer,
                "patient_extensions",
                case.scope,
                kind="profile",
                identity="fixture",
                key="commit-visibility",
                correlation=uuid4(),
                payload={
                    "identity": "fixture",
                    "effective_from": NOW,
                    "evidence": "synthetic:fixture",
                    "status": "pending",
                    "unavailable_reason": "approval_pending",
                    "settings": [{"name": "fixture", "value": "1", "unit": "fixture-unit"}],
                },
            )
            future = pool.submit(client.get, endpoint, params=params, headers=headers)
            deadline = monotonic() + 5
            with case.admin.connect() as admin:
                while monotonic() < deadline:
                    waiting = admin.execute(
                        text(
                            "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' "
                            "AND database=(SELECT oid FROM pg_database "
                            "WHERE datname=current_database()) "
                            "AND NOT granted)"
                        )
                    ).scalar_one()
                    if waiting:
                        break
                    assert not future.done()
                    sleep(0.02)
                else:
                    pytest.fail("Resolver did not wait for the uncommitted profile")
        assert future.result(timeout=5).json()["reason"] == "pending_review"


def test_archit_libre_mapping_uses_persistent_preview_and_canonical_commit(case: Case) -> None:
    from pathlib import Path

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    fixture = Path(__file__).parents[1] / "fixtures/milestone-d/synthetic-libre-history.csv"
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client:
        preview = client.post(
            f"{base}/imports/preview",
            headers=headers | {"Idempotency-Key": "archit-preview"},
            json={
                "device": "fictional-device",
                "csv": fixture.read_text(),
                "clock_zone": "America/New_York",
                "format_version": "synthetic-libre-csv-v1",
            },
        )
        assert preview.status_code == 201, preview.text
        result = preview.json()
        assert result["format_version"] == "synthetic-libre-csv-v1"
        assert result["rows"][0]["category"] == "historical_sensor"
        assert result["rows"][1]["normalized_mmol_l"] == "5.5"
        with case.admin.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM cgm_readings")).scalar_one() == 0
        commit = client.post(
            f"{base}/imports/commit",
            headers=headers | {"Idempotency-Key": "archit-commit"},
            json={"preview_id": result["id"], "sha256": result["sha256"], "accepted_rows": [1, 2]},
        )
        assert commit.status_code == 201, commit.text
        assert commit.json()["accepted"] == 2
        history = client.get(f"{base}/imports", headers=headers).json()["records"]
        assert history[0]["payload"]["accepted_rows"] == [1, 2]
        with case.admin.connect() as connection:
            observed = connection.execute(
                text("SELECT glucose_unit, event_time FROM cgm_readings ORDER BY event_time")
            ).all()
        assert [row.glucose_unit for row in observed] == ["mmol/L", "mg/dL"]
        assert observed[0].event_time.isoformat() == "2020-01-01T12:15:00+00:00"


def test_reconciled_import_replays_preexisting_receipt(case: Case) -> None:
    from hashlib import sha256
    from uuid import UUID

    from t1d_api.data.schemas import CGMInput
    from t1d_api.milestone_d.store import append, check_scope, get

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client:
        preview = client.post(
            f"{base}/imports/preview",
            headers=headers | {"Idempotency-Key": "preview"},
            json={"device": "legacy-device", "csv": CSV},
        ).json()
        identity = UUID(preview["id"])
        with case.database.sessions.begin() as session:
            check_scope(session, case.scope, case.principal, write=True)
            saved = get(session, "patient_extensions", case.scope, identity, "cgm_preview")
        candidates = saved.payload["candidates"]
        assert isinstance(candidates, dict)
        item = CGMInput.model_validate(candidates["1"])

        def legacy_record(session: Session, receipt: dict[str, Any]) -> None:
            append(
                session,
                "patient_extensions",
                case.scope,
                kind="cgm_commit",
                identity=str(identity),
                key="old-commit",
                correlation=uuid4(),
                payload={
                    "preview_id": str(identity),
                    "sha256": preview["sha256"],
                    "receipt": receipt,
                },
            )

        key = "import:" + sha256(f"{identity}:old-commit".encode()).hexdigest()
        old_receipt = case.service.ingest(
            case.scope,
            case.principal,
            "cgm",
            [item],
            key,
            uuid4(),
            on_commit=legacy_record,
        )
        replay = client.post(
            f"{base}/imports/commit",
            headers=headers | {"Idempotency-Key": "old-commit"},
            json={"preview_id": str(identity), "sha256": preview["sha256"], "accepted_rows": [1]},
        )
        assert replay.status_code == 201, replay.text
        assert replay.json()["reading_ids"] == old_receipt["reading_ids"]
        with case.admin.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM cgm_readings")).scalar_one() == 1


def test_optional_context_evidence_preserves_legacy_record_retry(case: Case) -> None:
    from t1d_api.milestone_d.contracts import ContextInput
    from t1d_api.milestone_d.store import append, check_scope

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(Settings(environment="test", enable_milestone_d=True), database=case.database)
    app.dependency_overrides[get_authenticator] = Auth
    body = {
        "identity": "preexisting-context",
        "context_kind": "sleep",
        "started_at": NOW,
        "completion": "partial",
        "source": "synthetic:report",
    }
    legacy = ContextInput.model_validate(body).model_dump(
        mode="json",
        exclude={"source_recorded_at", "missing_reason", "source_version"},
    )
    with case.database.sessions.begin() as session:
        check_scope(session, case.scope, case.principal, write=True)
        saved = append(
            session,
            "patient_extensions",
            case.scope,
            kind="context",
            identity="preexisting-context",
            key="previous-context",
            correlation=uuid4(),
            payload=legacy,
        )
    with TestClient(app) as client:
        retry = client.post(
            f"/api/v2/patients/{case.scope.patient_id}/milestone-d/records/context",
            headers={"X-Study-ID": str(case.scope.study_id), "Idempotency-Key": "previous-context"},
            json=body,
        )
        assert retry.status_code == 201, retry.text
        assert retry.json()["id"] == str(saved.id)


@pytest.mark.parametrize("enabled", [False, True])
def test_portion_review_fixture_respects_scope_and_food_review(
    case: Case,
    enabled: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from t1d_api.milestone_d import router as portion_routes

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(
        Settings(environment="test", enable_milestone_d=True),
        database=case.database,
        enable_synthetic_portions=enabled,
    )
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    with TestClient(app) as client:
        catalogue = seed_catalogue(client, base, headers)
        food = catalogue["foods"][0][0]
        url = f"{base}/portions/review"
        body = {"food_revision": food["id"]}
        response = client.post(url, headers=headers, json=body)
        assert response.status_code == 200
        assert response.json()["status"] == ("proposed" if enabled else "disabled")
        if not enabled:
            assert response.json()["estimated_grams"] is None
            return
        assert response.json()["estimated_grams"] == "100"
        assert response.json()["uncertainty_grams"] is None
        assert response.json()["food_revision"] == food["id"]
        assert (
            client.post(
                url, headers=headers | {"X-Study-ID": str(case.foreign_study)}, json=body
            ).status_code
            == 404
        )

        def fail_fixture(image: bytes, provenance: str) -> Never:
            raise ValueError("fixture failure")

        monkeypatch.setattr(portion_routes, "_fixture_portion", fail_fixture)
        failed = client.post(url, headers=headers, json=body)
        assert failed.status_code == 200 and failed.json()["status"] == "failed"
        draft = client.post(
            f"{base}/records/food",
            headers=headers | {"Idempotency-Key": "portion-unreviewed"},
            json=food["payload"] | {"identity": "portion-draft", "review": "provisional"},
        )
        assert draft.status_code == 201
        unavailable = client.post(url, headers=headers, json={"food_revision": draft.json()["id"]})
        assert unavailable.status_code == 200 and unavailable.json()["status"] == "unavailable"
    with case.admin.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM meals")).scalar_one() == 0
