"""Exercise Archit's synthetic preprocessing on real committed canonical readings."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Event
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import CGMInput
from t1d_api.data.service import audit as real_audit
from t1d_api.db.models import ConsentRecord
from t1d_api.db.session import Scope
from t1d_api.metabolic_inputs import capture_metabolic_inputs
from t1d_api.research_readiness import assess_readiness
from t1d_api.synthetic_forecast import persistence
from t1d_api.synthetic_forecast.canonical import canonical_forecast_features
from t1d_api.synthetic_forecast.contracts import HORIZONS, ForecastPoint, ForecastRequest, Reading
from t1d_api.synthetic_forecast.engine import Abstain, load_bundle, predict, snapshot
from t1d_api.synthetic_forecast.input_manifest import (
    ForecastInputManifest,
    prepare_manifest,
    reproduce_forecast,
)
from t1d_api.synthetic_forecast.persistence import ForecastPersistence

from .conftest import Case

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("complete", None),
        ("transport", None),
        ("transport-abstains", "IRREGULAR_CGM_GRID"),
        ("consent-after", None),
        ("consent-first", None),
        ("source-first", None),
        ("irregular", "IRREGULAR_CGM_GRID"),
        ("insufficient", "INSUFFICIENT_CGM_HISTORY"),
        ("missing", "CGM_QUALITY_UNRESOLVED"),
    ],
)
def test_canonical_forecast_features(
    case: Case, mode: str, expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    latest = datetime.now(UTC) - timedelta(seconds=10)
    rows: list[CGMInput] = []
    for index in range(1 if mode == "insufficient" else 0, 12):
        measured = latest - timedelta(minutes=(11 - index) * 5)
        if mode in {"irregular", "transport-abstains"} and index == 5:
            measured += timedelta(seconds=1)
        missing = mode == "missing" and index == 5
        unit = "mmol/L" if index % 2 else "mg/dL"
        value = Decimal(100 + index * 5)
        if unit == "mmol/L":
            value *= Decimal("0.0555")
        rows.append(
            CGMInput.model_validate(
                {
                    "source_event_ref": f"canonical-forecast-{index}",
                    "event_time": measured,
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": measured,
                    },
                    "glucose_value": None if missing else str(value),
                    "glucose_unit": unit,
                    "sensor_status": "missing" if missing else "valid",
                    "device_ref": "synthetic-device",
                }
            )
        )
    case.service.ingest(case.scope, case.principal, "cgm", rows, f"forecast-{mode}", uuid4())
    if mode.startswith("transport"):
        _check_transport(case, expected)
        return
    inputs = capture_metabolic_inputs(case.database, case.scope, kinds=("cgm",))
    if expected is not None:
        with pytest.raises(Abstain, match=f"^{expected}$"):
            canonical_forecast_features(inputs)
        return

    for index, event in enumerate(inputs.events):
        assert event.data["source_binding"] == {
            "source_ref": "synthetic:fixture",
            "source_version": "1",
            "source_event_ref": f"canonical-forecast-{index}",
            "stream_ref": "synthetic-device",
            "event_offset": "0:00:00",
        }
        assert event.data["recorded_at"] == rows[index].event_time
    readiness = assess_readiness(inputs)
    assert readiness.state == "criteria_pending"
    assert readiness.valid_cgm_instants == 12
    assert readiness.observed_span_seconds == 55 * 60

    online = canonical_forecast_features(inputs)
    offline_rows = [
        Reading(
            id=event.id,
            event_time=row.event_time,
            available_at=event.available_at,
            value=float(100 + index * 5),
            unit="mg/dL",
            quality="warning",
            valid_sensor=True,
            quality_flags=("INGESTED_AFTER_SOURCE_RECORDING",),
        )
        for index, (event, row) in enumerate(zip(inputs.events, rows, strict=True))
    ]
    offline = snapshot(offline_rows, inputs.cutoff)
    assert online.features == pytest.approx(offline.features)
    assert online.features[:4] == pytest.approx((1, 1.55, 1.275, 0.1))
    assert [reading.event_time for reading in online.readings] == [row.event_time for row in rows]
    assert {reading.unit for reading in online.readings} == {"mg/dL", "mmol/L"}

    bundle, artifact_sha, model_id = load_bundle()
    assert artifact_sha == "bb37755674b5bf201c7013cc71328bbc92e0b26d28bccc79385d36d8ea67c800"
    assert model_id.hex == artifact_sha[:32]
    model = next(item for item in bundle.models if item.profile == "persistence-v1")
    points = predict(online, model, HORIZONS)
    assert [point.glucose_mg_dl for point in points] == pytest.approx([155] * 4)
    assert [point.target_time for point in points] == [
        inputs.cutoff + timedelta(minutes=horizon) for horizon in HORIZONS
    ]

    request = ForecastRequest(input_cutoff=inputs.cutoff)

    def prepare(query: ForecastRequest) -> ForecastInputManifest:
        return prepare_manifest(
            case.scope,
            inputs,
            query,
            retention_policy_ref="test-only-fixture",
            retention=timedelta(minutes=5),
            audit_reference=uuid4(),
        )

    manifest = prepare(request)
    restored = ForecastInputManifest.model_validate_json(manifest.model_dump_json())
    assert restored.digest() == manifest.digest()
    assert restored.canonical_inputs_sha256 == inputs.digest()
    assert restored.feature_inputs_sha256 == online.sha256
    assert tuple(reading.id for reading in restored.readings) == tuple(
        event.id for event in inputs.events
    )
    assert reproduce_forecast(restored, manifest.digest()) == points
    tampered = restored.model_copy(update={"artifact_sha256": "0" * 64})
    with pytest.raises(Abstain, match="FORECAST_MANIFEST_INTEGRITY_FAILURE"):
        reproduce_forecast(tampered, manifest.digest())
    with pytest.raises(Abstain, match="FORECAST_ARTIFACT_MISMATCH"):
        reproduce_forecast(tampered, tampered.digest())
    with pytest.raises(Abstain, match="UNVERIFIED_HISTORICAL_VISIBILITY"):
        prepare(ForecastRequest(input_cutoff=inputs.cutoff - timedelta(seconds=1)))

    with pytest.raises(DataError, match="FORECAST_UNAVAILABLE"):
        ForecastPersistence(case.database).capture(case.scope, case.principal, uuid4())
    service = ForecastPersistence(case.database, enable_synthetic=True)

    def fail_audit(
        session: Session,
        scope: Scope,
        action: str,
        resource: str,
        resource_id: UUID | None,
        correlation: UUID,
    ) -> None:
        session.execute(text("SELECT 1/0"))

    with monkeypatch.context() as failing:
        failing.setattr(persistence, "audit", fail_audit)
        with pytest.raises(DBAPIError):
            service.capture(case.scope, case.principal, uuid4())
    with case.admin.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM forecast_manifests")).scalar_one() == 0
    identity, released = service.capture(case.scope, case.principal, uuid4())
    for foreign in (
        Scope(case.scope.actor_id, case.scope.study_id, case.foreign_patient),
        Scope(case.scope.actor_id, case.foreign_study, case.scope.patient_id),
    ):
        with pytest.raises(DataError, match="RESOURCE_UNAVAILABLE"):
            service.replay(foreign, case.principal, identity, uuid4())

    assert service.replay(case.scope, case.principal, identity, uuid4()) == released
    denied_export = uuid4()
    with monkeypatch.context() as failing:
        failing.setattr(persistence, "audit", fail_audit)
        with pytest.raises(DBAPIError):
            service.export_evidence(case.scope, case.principal, identity, denied_export)
    with case.admin.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM audit_events WHERE correlation_id=:id"),
                {"id": denied_export},
            ).scalar_one()
            == 0
        )
    with case.admin.begin() as connection:
        stored = connection.execute(
            text("SELECT manifest, expires_at-captured_at AS lifetime FROM forecast_manifests")
        ).one()
        assert stored.lifetime == timedelta(hours=24)
        assert {ref["source_version"] for ref in stored.manifest["sources"]} == {"1"}

    audit_entered, allow_commit, writer_started = Event(), Event(), Event()

    def pause_audit(
        session: Session,
        scope: Scope,
        action: str,
        resource: str,
        resource_id: UUID | None,
        correlation: UUID,
    ) -> None:
        real_audit(session, scope, action, resource, resource_id, correlation)
        audit_entered.set()
        assert allow_commit.wait(5)

    def withdraw() -> None:
        if mode.startswith("consent"):
            with Session(case.admin) as session, session.begin():
                effective_at = session.execute(text("SELECT clock_timestamp()")).scalar_one()
                writer_started.set()
                session.add(
                    ConsentRecord(
                        study_id=case.scope.study_id,
                        patient_id=case.scope.patient_id,
                        version=2,
                        status="revoked",
                        effective_at=effective_at,
                        actor_id=case.scope.actor_id,
                        synthetic=True,
                    )
                )
            return
        with case.admin.begin() as connection:
            writer_started.set()
            connection.execute(
                text("UPDATE data_sources SET approved=false WHERE study_id=:study"),
                {"study": case.scope.study_id},
            )

    denial = "RESOURCE_UNAVAILABLE" if mode.startswith("consent") else "FORECAST_SOURCE_UNAVAILABLE"
    if mode.endswith("-first"):
        original_reproduce = reproduce_forecast

        def withdraw_during_reproduction(
            manifest: ForecastInputManifest, digest: str
        ) -> list[ForecastPoint]:
            withdraw()
            return original_reproduce(manifest, digest)

        monkeypatch.setattr(persistence, "reproduce_forecast", withdraw_during_reproduction)
        denied = uuid4()
        with pytest.raises(DataError, match=denial):
            service.replay(case.scope, case.principal, identity, denied)
        monkeypatch.setattr(persistence, "reproduce_forecast", original_reproduce)
        with pytest.raises(DataError, match=denial):
            service.export_evidence(case.scope, case.principal, identity, denied)
        with case.admin.connect() as connection:
            assert (
                connection.execute(
                    text("SELECT count(*) FROM audit_events WHERE correlation_id=:id"),
                    {"id": denied},
                ).scalar_one()
                == 0
            )
        return

    monkeypatch.setattr(persistence, "audit", pause_audit)
    with ThreadPoolExecutor(max_workers=2) as workers:
        replay = workers.submit(service.replay, case.scope, case.principal, identity, uuid4())
        try:
            assert audit_entered.wait(5)
            withdrawal = workers.submit(withdraw)
            assert writer_started.wait(5)
            with pytest.raises(TimeoutError):
                withdrawal.result(timeout=0.2)
        finally:
            allow_commit.set()
        assert replay.result(timeout=5) == released
        withdrawal.result(timeout=5)
    with pytest.raises(DataError, match=denial):
        service.replay(case.scope, case.principal, identity, uuid4())
    with pytest.raises(DataError, match=denial):
        service.export_evidence(case.scope, case.principal, identity, uuid4())


def _check_transport(case: Case, abstention: str | None) -> None:
    path = f"/api/v1/patients/{case.scope.patient_id}/synthetic-forecasts"
    headers = {"X-Study-ID": str(case.scope.study_id)}
    request = {"version": "synthetic-forecast-v1"}

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    with TestClient(create_app(Settings(environment="test"), database=case.database)) as disabled:
        assert disabled.post(path, headers=headers, json=request).status_code == 404
    app = create_app(
        Settings(environment="test"),
        database=case.database,
        enable_synthetic_forecasts=True,
    )
    with TestClient(app) as client:
        assert client.post(path, headers=headers, json=request).status_code == 401
        app.dependency_overrides[get_authenticator] = Auth
        assert (
            client.post(
                path, headers={"X-Study-ID": str(case.foreign_study)}, json=request
            ).status_code
            == 404
        )
        assert (
            client.post(path, headers=headers, json={**request, "horizon_minutes": 15}).status_code
            == 422
        )
        result = client.post(path, headers=headers, json=request)
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        body = result.json()
        assert body["scope"] == "disposable-synthetic-research"
        if abstention is not None:
            assert (body["status"], body["reason"], body["points"]) == ("abstained", abstention, [])
            assert body["manifest_id"] is None
            return

        assert body["status"] == "forecast"
        assert body["cadence_minutes"] == 5
        assert [point["horizon_minutes"] for point in body["points"]] == [30, 60, 90, 120]
        replay_path = f"{path}/{body['manifest_id']}/replay"
        replay = client.post(replay_path, headers=headers)
        assert replay.status_code == 200
        assert replay.json() == {**body, "operation": "replay"}
        export_path = f"{path}/{body['manifest_id']}/evidence"
        assert (
            client.post(export_path, headers={"X-Study-ID": str(case.foreign_study)}).status_code
            == 404
        )
        exported = client.post(export_path, headers=headers)
        assert exported.status_code == 200, exported.text
        assert exported.headers["Cache-Control"] == "no-store"
        proof = exported.json()
        assert proof["points"] == body["points"]
        assert proof["committed_visibility"] == "verified-fresh-capture"
        assert proof["artifact_reproduced"] is True
        assert proof["independently_observed_outcomes"] == "not-assessed"
        assert proof["forecast"]["inputs"]["id"] == body["manifest_id"]
        with case.admin.begin() as connection:
            assert (
                connection.execute(
                    text(
                        "SELECT count(*) FROM audit_events WHERE id IN (:capture,:release) "
                        "AND resource_id=:manifest AND outcome='recorded'"
                    ),
                    {
                        "capture": proof["capture_audit_id"],
                        "release": proof["export_audit_id"],
                        "manifest": body["manifest_id"],
                    },
                ).scalar_one()
                == 2
            )
            connection.execute(
                text("ALTER TABLE forecast_manifests DISABLE TRIGGER immutable_forecast_manifest")
            )
            connection.execute(text("UPDATE forecast_manifests SET digest=repeat('0',64)"))
        assert client.post(replay_path, headers=headers).status_code == 503
        assert client.post(export_path, headers=headers).status_code == 503
        with case.admin.begin() as connection:
            connection.execute(
                text(
                    "UPDATE forecast_manifests SET captured_at=now()-interval '25 hours', "
                    "expires_at=now()-interval '1 hour'"
                )
            )
        expired = client.post(replay_path, headers=headers)
        assert expired.status_code == 404
        assert client.post(export_path, headers=headers).status_code == 404
        assert expired.json()["error"]["code"] == "FORECAST_MANIFEST_UNAVAILABLE"


@pytest.mark.parametrize("case", ["0006_food_references"], indirect=True)
def test_forecast_upgrade_from_populated_0006(case: Case) -> None:
    config = Config("alembic.ini")
    command.upgrade(config, "0007_forecast_manifests")
    with case.admin.begin() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0007_forecast_manifests"
        )
        assert connection.execute(text("SELECT count(*) FROM patients")).scalar_one() > 0
        connection.execute(
            text(
                "INSERT INTO forecast_manifests "
                "(id, study_id, patient_id, captured_at, expires_at, digest, manifest) "
                "VALUES (:id, :study, :patient, now()-interval '25 hours', "
                "now()-interval '1 hour', repeat('0', 64), '{}')"
            ),
            {"id": uuid4(), "study": case.scope.study_id, "patient": case.scope.patient_id},
        )
    command.upgrade(config, "head")
    assert case.database.check()
    command.downgrade(config, "0007_forecast_manifests")
    with case.admin.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM forecast_manifests")).scalar_one() == 1
    with pytest.raises(RuntimeError, match="forecast manifests exist"):
        command.downgrade(config, "0006_food_references")
    with case.admin.begin() as connection:
        assert (
            connection.execute(
                text("SELECT public.t1d_cleanup_expired_synthetic_forecasts()")
            ).scalar_one()
            == 1
        )
    command.downgrade(config, "0006_food_references")
    with case.admin.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM patients")).scalar_one() > 0
