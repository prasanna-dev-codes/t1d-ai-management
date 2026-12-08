"""Actual persisted expanded application records using one disposable patient scope."""

from datetime import UTC, datetime
from typing import Any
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
