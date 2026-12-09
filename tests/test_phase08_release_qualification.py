"""Phase 08 qualification against the Cycle 2 synthetic HTTP release path."""

import json
import os
import subprocess
from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.context_capture import ContextualMetabolicInputs
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.db.session import Database, Scope
from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.milestone_d.contracts import SettingResolution
from t1d_api.research_protocols import assess_protocols
from t1d_api.synthetic_forecast import input_manifest, persistence
from t1d_api.synthetic_forecast.contracts import ForecastRequest
from t1d_api.synthetic_forecast.input_manifest import prepare_manifest, reproduce_forecast
from t1d_api.synthetic_forecast.router import SyntheticForecastResponse
from t1d_memory.contracts import Event

NOW = datetime(2025, 1, 1, tzinfo=UTC)
STUDY, PATIENT, ACTOR = (UUID(int=i) for i in (101, 102, 103))
SCOPE = Scope(ACTOR, STUDY, PATIENT)
PATH = f"/api/v1/patients/{PATIENT}/synthetic-forecasts"
HEADERS = {"X-Study-ID": str(STUDY)}
BODY = {"version": "synthetic-forecast-v1"}


def canonical(mode: str) -> MetabolicInputs:
    events = []
    for index in range(12):
        stamp = NOW - timedelta(minutes=(11 - index) * 5)
        if mode == "stale":
            stamp -= timedelta(minutes=6)
        if mode == "irregular" and index == 5:
            stamp += timedelta(seconds=1)
        events.append(
            Event(
                id=UUID(int=index + 1),
                study_id=STUDY,
                patient_id=PATIENT,
                kind="cgm",
                event_time=stamp,
                available_at=stamp,
                revision=1,
                source_chain=f"fixture:{index}",
                quality="accepted",
                data={
                    "glucose_unit": "mg/dL",
                    "sensor_status": "valid",
                    "quality_flags": (),
                    "glucose_value": Decimal(100 if mode == "valid" else 35),
                },
            )
        )
    if mode == "empty":
        events.clear()
    if mode == "short":
        events.pop(0)
    if mode == "foreign":
        events[0] = events[0].model_copy(update={"patient_id": uuid4()})
    return MetabolicInputs(NOW, tuple(events))


@pytest.fixture
def transport(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, dict[str, str], list[str]]]:
    state = {"input": "domain", "fault": ""}
    trail: list[str] = []
    database = cast(
        Database,
        SimpleNamespace(
            check=lambda: True,
            close=lambda: None,
            sessions=SimpleNamespace(
                begin=lambda: nullcontext(SimpleNamespace(flush=lambda: None))
            ),
        ),
    )
    principal = Principal(
        subject_id=ACTOR,
        roles=frozenset({Role.RESEARCHER}),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return principal

    def authorize(session: object, scope: Scope, actor: Principal) -> None:
        assert scope == SCOPE and actor == principal
        trail.append("authorize")
        if state["fault"] == "revoke" and len(trail) > 1:
            raise DataError(404, "FORECAST_UNAVAILABLE")

    def audit(*args: object) -> None:
        trail.append(str(args[2]))
        if state["fault"] == "audit":
            raise SQLAlchemyError("private-fixture-detail")

    monkeypatch.setattr(persistence, "_authorize", authorize)
    monkeypatch.setattr("t1d_api.app.failure_audit", lambda *args: None)
    monkeypatch.setattr(
        persistence, "capture_metabolic_inputs", lambda *a, **k: canonical(state["input"])
    )
    monkeypatch.setattr(persistence, "audit", audit)
    app = create_app(
        Settings(environment="test"), database=database, enable_synthetic_forecasts=True
    )
    app.dependency_overrides[get_authenticator] = Auth
    with TestClient(app) as client:
        yield client, state, trail


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        ("domain", "FORECAST_OUTSIDE_MODEL_DOMAIN"),
        ("empty", "NO_CGM_HISTORY"),
        ("short", "INSUFFICIENT_CGM_HISTORY"),
        ("stale", "STALE_CGM"),
        ("irregular", "IRREGULAR_CGM_GRID"),
    ],
)
def test_withhold_all_horizons(
    transport: tuple[TestClient, dict[str, str], list[str]], mode: str, reason: str
) -> None:
    client, state, trail = transport
    state["input"] = mode
    response = client.post(PATH, json=BODY, headers=HEADERS)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["status"], body["reason"], body["points"], body["manifest_id"]) == (
        "abstained",
        reason,
        [],
        None,
    )
    assert trail == ["authorize", "authorize", "forecast_abstention"]


@pytest.mark.parametrize(("fault", "status"), [("revoke", 404), ("audit", 503)])
def test_abstention_release_failure(
    transport: tuple[TestClient, dict[str, str], list[str]], fault: str, status: int
) -> None:
    client, state, _ = transport
    state["fault"] = fault
    response = client.post(PATH, json=BODY, headers=HEADERS)
    assert response.status_code == status
    assert all(
        k not in response.text for k in ("glucose_mg_dl", "private-fixture-detail", "manifest_id")
    )
    assert response.headers["cache-control"] == "no-store"


def test_integrity_and_request_failures(
    transport: tuple[TestClient, dict[str, str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state, trail = transport
    assert client.post(PATH, json=BODY | {"profile": "unknown"}, headers=HEADERS).status_code == 422
    assert not trail
    state["input"] = "foreign"
    response = client.post(PATH, json=BODY, headers=HEADERS)
    assert response.status_code == 503 and "glucose_mg_dl" not in response.text
    state["input"] = "valid"

    def broken_bundle() -> None:
        raise ValueError("private-fixture-detail")

    monkeypatch.setattr(input_manifest, "load_bundle", broken_bundle)
    response = client.post(PATH, json=BODY, headers=HEADERS)
    assert response.status_code == 503
    assert "private-fixture-detail" not in response.text and "glucose_mg_dl" not in response.text


def test_positive_control_uses_the_same_versioned_bundle() -> None:
    manifest = prepare_manifest(
        SCOPE,
        canonical("valid"),
        ForecastRequest(input_cutoff=NOW),
        retention_policy_ref="fixture",
        retention=timedelta(hours=1),
        audit_reference=uuid4(),
    )
    points = reproduce_forecast(manifest, manifest.digest())
    assert [p.horizon_minutes for p in points] == [30, 60, 90, 120]
    assert all(0 < p.lower_mg_dl <= p.glucose_mg_dl <= p.upper_mg_dl for p in points)


@pytest.mark.parametrize("reason", ["missing", "revoked", "pending_review", "history_limit"])
def test_clinical_protocols_withhold_numbers_even_with_fresh_cgm(reason: str) -> None:
    resolution = SettingResolution.model_validate({"status": "unavailable", "reason": reason})
    evidence = ContextualMetabolicInputs(
        "contextual-metabolic-inputs-v1",
        canonical("valid"),
        NOW - timedelta(days=1),
        (),
        (),
        (),
        (("synthetic-setting", resolution),),
        (),
        (),
    )
    results = assess_protocols(evidence)
    assert {item.protocol for item in results} == {
        "active_insulin",
        "meal_simulation",
        "correction_simulation",
        "combined",
    }
    for item in results:
        assert item.status == "unavailable"
        assert set(vars(item)) == {
            "version",
            "protocol",
            "status",
            "reason_codes",
            "glucose_revisions",
            "meal_revision",
        }
        assert item.meal_revision is None
        expected = (
            ()
            if item.protocol == "active_insulin"
            else tuple(event.id for event in evidence.canonical.events)
        )
        assert item.glucose_revisions == expected
        assert {
            "INDEPENDENT_PROTOCOL_APPROVAL_REQUIRED",
            "REVIEWED_SETTINGS_UNAVAILABLE",
            "ACTUAL_DELIVERY_EVIDENCE_INCOMPLETE",
            "QUALIFIED_NUMERICAL_MODEL_AND_UNCERTAINTY_UNAVAILABLE",
        } <= set(item.reason_codes)


def test_phase08_browser(transport: tuple[TestClient, dict[str, str], list[str]]) -> None:
    config = {k: os.getenv("T1D_PHASE08_" + k.upper()) for k in ("driver", "chrome", "origin")}
    if not all(config.values()):
        pytest.skip("Requires the local V2 test frontend, Chromium and Playwright")
    client, _, _ = transport
    response = client.post(PATH, json=BODY, headers=HEADERS)
    assert response.status_code == 200 and response.json()["status"] == "abstained"
    manifest = prepare_manifest(
        SCOPE,
        canonical("valid"),
        ForecastRequest(input_cutoff=NOW),
        retention_policy_ref="fixture",
        retention=timedelta(hours=1),
        audit_reference=uuid4(),
    )
    issued = SyntheticForecastResponse(
        operation="capture",
        status="forecast",
        manifest_id=manifest.id,
        points=reproduce_forecast(manifest, manifest.digest()),
        reason=None,
    )
    subprocess.run(
        ["node", "tests/integration/phase08_output_browser.mjs"],
        input=json.dumps(
            config
            | {
                "issued": issued.model_dump(mode="json"),
                "withheld": response.json(),
                "study": str(STUDY),
                "patient": str(PATIENT),
            }
        ),
        text=True,
        timeout=120,
        check=True,
    )
