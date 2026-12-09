"""Verify the contextual capture against committed Milestone D records."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.context_capture import capture_contextual_inputs
from t1d_api.research_protocols import assess_protocols

from .conftest import Case
from .test_milestone_d import seed_catalogue


@pytest.mark.integration
def test_context_capture_pins_typed_actual_intent_and_weighing(case: Case) -> None:
    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    app = create_app(
        Settings(environment="test", enable_milestone_d=True),
        database=case.database,
        enable_synthetic_reports=True,
    )
    app.dependency_overrides[get_authenticator] = Auth
    base = f"/api/v2/patients/{case.scope.patient_id}/milestone-d"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    now = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    with TestClient(app) as client:
        catalogue = seed_catalogue(client, base, headers)
        food, reference = catalogue["foods"][0]

        def persist(path: str, body: dict[str, object]) -> dict[str, object]:
            response = client.post(
                f"{base}/{path}", headers=headers | {"Idempotency-Key": str(uuid4())}, json=body
            )
            assert response.status_code == 201, response.text
            result: dict[str, object] = response.json()
            return result

        shared = {
            "product_revision": catalogue["product"]["id"],
            "event_time": now,
            "source": "synthetic:fixture",
            "source_version": "1",
            "missing_reason": "unknown",
        }
        reported = persist(
            "records/delivery",
            shared
            | {
                "identity": "capture-reported",
                "event_kind": "reported_actual",
            },
        )
        planned = persist(
            "records/delivery",
            shared
            | {
                "identity": "capture-planned",
                "event_kind": "planned",
            },
        )
        sleep = persist(
            "records/context",
            {
                "identity": "capture-sleep",
                "context_kind": "sleep",
                "started_at": now,
                "completion": "partial",
                "source": "synthetic:fixture",
                "source_version": "1",
            },
        )
        receipt = persist(
            "meals/confirm",
            {
                "identity": "capture-meal",
                "event_time": now,
                "recorded_at": now,
                "reviewed": True,
                "record_measurement_provenance": True,
                "components": [
                    {
                        "food_revision": food["id"],
                        "reference_revision": reference["id"],
                        "grams": "50",
                        "measured_at": now,
                        "source": "synthetic:bench-scale",
                    }
                ],
            },
        )
        report_url = f"{base}/research-evidence"
        denied = client.get(report_url, headers={"X-Study-ID": str(case.foreign_study)})
        assert denied.status_code == 404
        report = client.get(report_url, headers=headers)
        assert report.status_code == 200, report.text
        body = report.json()
        assert (
            body["weighed_meal_count"]
            == body["actual_delivery_count"]
            == body["insulin_intent_count"]
            == 1
        )
        assert body["context_count"] == 1
        evidence = {row["revision_id"]: row for row in body["extension_evidence"]}
        assert evidence[reported["id"]]["classification"] == "delivered"
        assert evidence[planned["id"]]["classification"] == "insulin_intent"
        assert evidence[sleep["id"]]["source_version"] == "1"
        assert evidence[reported["id"]]["product_revision"] == catalogue["product"]["id"]
        assert "INDEPENDENT_PROTOCOL_APPROVAL_REQUIRED" in body["protocol_unavailable"]["combined"]
        by_protocol = {row["protocol"]: row for row in body["protocol_evidence"]}
        combined = by_protocol["combined"]
        meal_ids = receipt["meal_ids"]
        assert isinstance(meal_ids, list)
        assert combined["meal_revision"] == meal_ids[0]
        assert combined["food_revisions"] == [food["id"]]
        assert combined["nutrient_revisions"] == [reference["id"]]
        assert combined["delivery_revisions"] == [reported["id"]]
        assert combined["uncertainty"] == "unqualified"
        assert combined["capture_sha256"] == body["canonical_sha256"]
        assert by_protocol["correction_simulation"]["meal_revision"] is None
        assert by_protocol["active_insulin"]["cgm_revisions"] == []
        eligibility = body["feature_eligibility"]
        assert eligibility["capture_sha256"] == body["canonical_sha256"]
        factors = {entry["feature"]: entry for entry in eligibility["items"]}
        assert factors["delivered.reported_actual"]["status"] == "missing"
        assert factors["delivered.reported_actual"]["value"] is None
        assert factors["delivered.reported_actual"]["revision_id"] == reported["id"]
        assert factors["insulin_intent.planned"]["revision_id"] == planned["id"]
        assert factors["context.sleep"]["reason"] == "PARTIAL_INTERVAL"
        assert factors["context.sleep"]["ledger_recorded_at"] is not None
        assert factors["context.sleep"]["available_at"] is None
        assert factors["meal.estimated_portion"]["status"] == "unsupported"
        assert factors["meal.measured_portion.0"]["dependencies"] == [food["id"], reference["id"]]
        assert factors["meal.carbohydrate_g"]["normalized_unit"] == "g"
        assert factors["meal.carbohydrate_g"]["method"]
        with case.admin.connect() as connection:
            recorded = connection.execute(
                text(
                    "SELECT count(*) FROM audit_events WHERE correlation_id=:correlation "
                    "AND action='research_evidence_report' AND outcome='recorded' "
                    "AND resource_id=:report AND actor_ref=:actor"
                ),
                {
                    "correlation": combined["audit_correlation_id"],
                    "report": body["id"],
                    "actor": str(case.scope.actor_id),
                },
            ).scalar_one()
            assert recorded == 1
    captured = capture_contextual_inputs(
        case.database,
        case.scope,
        case.principal,
        lookback=timedelta(days=1),
        settings=("insulin_to_carb_ratio",),
    )
    assert [str(item.reference.revision_id) for item in captured.actual_delivery] == [
        reported["id"]
    ]
    assert [str(item.reference.revision_id) for item in captured.insulin_intent] == [planned["id"]]
    assert [str(item.reference.revision_id) for item in captured.context] == [sleep["id"]]
    assert captured.actual_delivery[0].reference.source_version == "1"
    assert captured.actual_delivery[0].payload.missing_reason == "unknown"
    [meal] = captured.canonical.events
    [measurement_entry] = captured.weighing
    assert measurement_entry[0] == meal.id
    assert receipt["meal_ids"] == [str(meal.id)]
    assert measurement_entry[1][0].food_revision == UUID(food["id"])
    assert measurement_entry[1][0].source == "synthetic:bench-scale"
    assert captured.settings[0][1].status == "unavailable"
    protocols = {
        delta.protocol: delta
        for delta in assess_protocols(captured, confirmed_meal_revision=meal.id)
    }
    assert set(protocols) == {
        "active_insulin",
        "meal_simulation",
        "correction_simulation",
        "combined",
    }
    assert all(delta.status == "unavailable" for delta in protocols.values())
    assert "ACTUAL_DELIVERY_EVIDENCE_INCOMPLETE" in protocols["active_insulin"].reason_codes
    assert "GLUCOSE_RESEARCH_INPUT_UNAVAILABLE" in protocols["correction_simulation"].reason_codes
    assert "CONFIRMED_WEIGHED_MEAL_EVIDENCE_UNAVAILABLE" not in protocols["combined"].reason_codes
    assert (
        "CONFIRMED_WEIGHED_MEAL_EVIDENCE_UNAVAILABLE" in assess_protocols(captured)[3].reason_codes
    )

    for ineligible_meal in (
        meal.model_copy(update={"quality": "quarantined"}),
        meal.model_copy(update={"data": {**meal.data, "status": "draft"}}),
    ):
        corrected_capture = replace(
            captured, canonical=replace(captured.canonical, events=(ineligible_meal,))
        )
        combined = assess_protocols(corrected_capture, confirmed_meal_revision=meal.id)[3]
        assert "CONFIRMED_WEIGHED_MEAL_EVIDENCE_UNAVAILABLE" in combined.reason_codes

    with pytest.raises(ValueError, match="unverified_historical_visibility"):
        capture_contextual_inputs(
            case.database,
            case.scope,
            case.principal,
            lookback=timedelta(days=1),
            historical_cutoff=datetime.now(UTC),
        )
