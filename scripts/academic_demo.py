"""Launch the interactive, disposable synthetic demonstration on loopback."""

import json
import os
import re
import secrets
import socket
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hmac import compare_digest
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal
from t1d_api.config import Settings
from t1d_api.contracts import Role
from t1d_api.db.models import AccessGrant, ConsentRecord, DataSource, Patient, ResearchStudy
from t1d_api.db.session import Database
from t1d_vision.candidate import CandidateRuntime

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("submitter", "custodian", "evaluator", "reviewer")


class LocalStudyAuthenticator:
    def __init__(self, sessions: dict[str, tuple[str, Principal]]) -> None:
        self.sessions = sessions

    async def authenticate(self, request: Request) -> Principal | None:
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return None
        token = header[7:]
        if not token.isascii():
            return None
        for expected, principal in self.sessions.values():
            if compare_digest(token, expected):
                return principal
        return None


def port(setting: str, default: int) -> int:
    value = int(os.getenv(setting, str(default)))
    if not 1024 <= value <= 65535:
        raise ValueError(f"{setting} must be an unprivileged TCP port")
    return value


def verify_ports() -> tuple[int, int]:
    api, web = port("T1D_DEMO_API_PORT", 8001), port("T1D_DEMO_WEB_PORT", 3000)
    if api == web:
        raise ValueError("API and web must use different ports")
    for value in (api, web):
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1", value))
            except OSError as error:
                raise ValueError(f"Local port {value} is unavailable") from error
    return api, web


def verify_runner() -> URL:
    url = make_url(os.environ["T1D_TEST_ADMIN_URL"])
    container = os.environ["T1D_TEST_POSTGRES_CONTAINER"]
    if (
        url.host != "127.0.0.1"
        or url.database != "t1d_tests"
        or not re.fullmatch(r"t1d-p2-tests-[a-f0-9]{12}", container)
    ):
        raise ValueError("The demo requires the disposable PostgreSQL runner")
    status = subprocess.check_output(
        [
            "docker",
            "inspect",
            "--format",
            '{{index .Config.Labels "t1d.purpose"}} {{json .NetworkSettings.Ports}}',
            container,
        ],
        text=True,
        timeout=10,
    ).strip()
    label, _, ports = status.partition(" ")
    bindings = json.loads(ports).get("5432/tcp", [])
    if label != "disposable-tests" or not any(
        item["HostIp"] == url.host and item["HostPort"] == str(url.port) for item in bindings
    ):
        raise ValueError("The provided database is not the verified disposable demo container")
    name = "t1d_test_" + uuid4().hex
    with psycopg.connect(url.render_as_string(hide_password=False), autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return url.set(drivername="postgresql+psycopg", database=name)


def provision(url: URL) -> tuple[str, str, dict[str, tuple[str, Principal]]]:
    os.environ["T1D_MIGRATION_DATABASE_URL"] = url.render_as_string(hide_password=False)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    principal_expiry = datetime.now(UTC) + timedelta(hours=4)
    sessions = {
        role: (
            secrets.token_urlsafe(32),
            Principal(
                subject_id=uuid4(), roles=frozenset({Role.RESEARCHER}), expires_at=principal_expiry
            ),
        )
        for role in ROLES
    }
    study, patient = uuid4(), uuid4()
    submitter = sessions["submitter"][1].subject_id
    admin = create_engine(url, hide_parameters=True)
    try:
        with Session(admin) as session, session.begin():
            session.add(ResearchStudy(id=study, reference="academic-demo", synthetic=True))
            session.flush()
            session.add(
                Patient(
                    id=patient,
                    study_id=study,
                    research_subject_ref="synthetic-participant",
                    status="active",
                    provenance={"source_type": "synthetic"},
                )
            )
            session.flush()
            session.add(
                ConsentRecord(
                    patient_id=patient,
                    study_id=study,
                    version=1,
                    status="granted",
                    effective_at=datetime.now(UTC),
                    actor_id=submitter,
                    synthetic=True,
                )
            )
            session.add_all(
                AccessGrant(
                    patient_id=patient,
                    study_id=study,
                    actor_id=principal.subject_id,
                    can_read=True,
                    can_write=True,
                    valid_until=principal_expiry,
                    approved_by=submitter,
                    revoked=False,
                )
                for _, principal in sessions.values()
            )
            session.add_all(
                DataSource(
                    study_id=study,
                    source_ref=reference,
                    source_version="1",
                    source_type=kind,
                    approved=True,
                    license_reference="authored-synthetic",
                )
                for reference, kind in (
                    ("synthetic:fixture", "synthetic"),
                    ("synthetic:demo", "synthetic"),
                    ("synthetic:model", "model"),
                )
            )
    finally:
        admin.dispose()
    return str(study), str(patient), sessions


def seed(client: TestClient, study: str, patient: str, token: str, research: bool) -> None:
    v1 = f"/api/v1/patients/{patient}"
    v2 = f"/api/v2/patients/{patient}/milestone-d"
    now = datetime.now(UTC).replace(microsecond=0)
    headers = {"X-Study-ID": study, "Authorization": f"Bearer {token}"}

    def post(path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = client.post(path, json=body, headers=headers | {"Idempotency-Key": uuid4().hex})
        if response.status_code not in {200, 201}:
            error = response.json().get("error", {})
            raise RuntimeError(
                f"Synthetic seed step {path.rsplit('/', 1)[-1]}: "
                f"{response.status_code} {error.get('code', '')}"
            )
        result: dict[str, Any] = response.json()
        return result

    food = post(
        v2 + "/records/food",
        {
            "identity": "demo-grain-bowl",
            "name": "Synthetic grain bowl",
            "aliases": ["bowl", "rice"],
            "locale": "en-IN",
            "preparation": "steamed",
            "ingredient_scope": "authored demo recipe",
            "source": "synthetic:demo",
            "review": "approved",
        },
    )
    reference = post(
        v2 + "/records/reference",
        {
            "identity": "demo-grain-reference",
            "food_revision": food["id"],
            "publisher": "Academic synthetic fixture",
            "release": "1",
            "item": "grain-bowl",
            "source": "synthetic:demo",
            "usage_basis": "authored synthetic fixture",
            "preparation": "steamed",
            "basis_g": "100",
            "review": "approved",
            "nutrients": [
                {"nutrient": key, "value": value}
                for key, value in (
                    ("carbohydrate_g", "20"),
                    ("protein_g", "5"),
                    ("fat_g", "2"),
                    ("energy_kcal", "120"),
                )
            ]
            + [{"nutrient": "sodium_mg", "value": None, "missing": "not_reported"}],
        },
    )
    product = post(
        v2 + "/records/product",
        {
            "identity": "demo-synthetic-pen",
            "brand": "Synthetic study pen",
            "ingredient": "fixture",
            "formulation": "authored demonstration",
            "market": "synthetic",
            "presentation": "pen",
            "label_evidence": "synthetic:demo",
            "review": "approved",
            "available_from": (now - timedelta(days=4)).isoformat(),
        },
    )
    post(
        v2 + "/records/profile",
        {
            "identity": "demo-profile",
            "effective_from": now.isoformat(),
            "evidence": "synthetic:demo",
            "status": "pending",
            "settings": [],
            "unavailable_reason": "approval_pending",
        },
    )
    readings: list[dict[str, Any]] = []
    for day in (2, 1, 0):
        meal_time = now - timedelta(days=day, minutes=10)
        post(
            v2 + "/meals/confirm",
            {
                "identity": f"demo-meal-{day}",
                "event_time": meal_time.isoformat(),
                "recorded_at": now.isoformat(),
                "reviewed": True,
                "record_measurement_provenance": True,
                "components": [
                    {
                        "food_revision": food["id"],
                        "reference_revision": reference["id"],
                        "grams": "150",
                        "measured_at": meal_time.isoformat(),
                        "source": "synthetic:demo-scale",
                    }
                ],
            },
        )
        first = meal_time if day else now - timedelta(minutes=55, seconds=15)
        for index in range(25 if day else 12):
            point = first + timedelta(minutes=index * 5)
            value = 100 + min(index, 24 - index)
            if day == 2:
                value = 98 + 2 * min(index, 12) - max(index - 12, 0)
            if day == 1:
                value = 102 + min(index, 24 - index)
            readings.append(
                {
                    "source_event_ref": f"demo-cgm-{day}-{index}",
                    "event_time": point.isoformat(),
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:demo",
                        "source_version": "1",
                        "recorded_at": point.isoformat(),
                    },
                    "glucose_value": str(value),
                    "glucose_unit": "mg/dL",
                    "sensor_status": "valid",
                    "device_ref": "demo-sensor",
                }
            )
    gap = now - timedelta(hours=3)
    readings.append(
        {
            "source_event_ref": "demo-cgm-missing",
            "event_time": gap.isoformat(),
            "provenance": {
                "source_type": "synthetic",
                "source_ref": "synthetic:demo",
                "source_version": "1",
                "recorded_at": gap.isoformat(),
            },
            "glucose_value": None,
            "glucose_unit": "mg/dL",
            "sensor_status": "missing",
            "device_ref": "demo-sensor",
        }
    )
    post(v1 + "/cgm-readings", {"readings": readings})
    post(
        v2 + "/records/delivery",
        {
            "identity": "demo-delivery",
            "event_kind": "reported_actual",
            "product_revision": product["id"],
            "event_time": (now - timedelta(minutes=35)).isoformat(),
            "quantity": "1.5",
            "unit": "U",
            "source": "synthetic:demo",
            "source_version": "1",
        },
    )
    post(
        v2 + "/records/context",
        {
            "identity": "demo-activity",
            "context_kind": "activity",
            "completion": "complete",
            "started_at": (now - timedelta(hours=2)).isoformat(),
            "ended_at": (now - timedelta(hours=1, minutes=40)).isoformat(),
            "value": "2",
            "unit_or_scale": "synthetic-demo-scale-v1",
            "source": "synthetic:demo",
            "source_version": "1",
        },
    )
    for delivery_id, kind, at, quantity in (
        ("prior-reported", "reported_actual", now - timedelta(days=2, minutes=25), "1"),
        ("current-plan", "planned", now - timedelta(minutes=18), None),
    ):
        post(
            v2 + "/records/delivery",
            {
                "identity": f"demo-{delivery_id}",
                "event_kind": kind,
                "product_revision": product["id"],
                "event_time": at.isoformat(),
                "quantity": quantity,
                "unit": "U" if quantity else None,
                "missing_reason": None if quantity else "not_reported",
                "source": "synthetic:demo",
                "source_version": "1",
            },
        )
    for key, kind, start, end in (
        (
            "prior-activity",
            "activity",
            now - timedelta(days=1, minutes=60),
            now - timedelta(days=1, minutes=35),
        ),
        ("recent-sleep", "sleep", now - timedelta(hours=8), now - timedelta(hours=2)),
    ):
        post(
            v2 + "/records/context",
            {
                "identity": f"demo-{key}",
                "context_kind": kind,
                "completion": "complete",
                "started_at": start.isoformat(),
                "ended_at": end.isoformat(),
                "missing_reason": "not_reported",
                "source": "synthetic:demo",
                "source_version": "1",
            },
        )
    if research:
        post(v1 + "/memory/rebuild", {"definition_version": "research-response120-context120-v1"})


def serve() -> None:
    api_port, web_port = verify_ports()
    url = verify_runner()
    study, patient, sessions = provision(url)
    database = Database(
        url.set(
            username="t1d_runtime",
            password=os.environ["T1D_TEST_RUNTIME_PASSWORD"],
        ).render_as_string(hide_password=False)
    )

    artifact_path = os.getenv("T1D_DEMO_ONNX_ROOT")
    artifact_pin = os.getenv("T1D_DEMO_ONNX_MANIFEST_SHA256")
    if bool(artifact_path) != bool(artifact_pin):
        raise ValueError("Set both the authorized ONNX directory and its manifest SHA-256")
    vision = (
        CandidateRuntime(Path(artifact_path).resolve(strict=True), artifact_pin)
        if (artifact_path and artifact_pin)
        else None
    )
    if vision is not None and not vision.status().available:
        raise ValueError("The local ONNX candidate failed its pinned readiness check")
    research = os.getenv("T1D_DEMO_RESEARCH") == "1"
    origin = f"http://127.0.0.1:{web_port}"
    settings = Settings(
        environment="test",
        enable_milestone_d=True,
        cors_origins=[origin],
        memory_neo4j_uri=os.environ["T1D_TEST_NEO4J_URI"] if research else None,
        memory_neo4j_user="neo4j" if research else None,
        memory_neo4j_password=SecretStr(os.environ["T1D_TEST_NEO4J_PASSWORD"])
        if research
        else None,
    )

    def demo_app() -> FastAPI:
        app = create_app(
            settings,
            database=database,
            vision_candidate=vision,
            enable_synthetic_portions=research,
            enable_synthetic_memory=research,
            enable_synthetic_forecasts=research,
            enable_synthetic_personalization=research,
            enable_synthetic_reports=research,
        )
        app.state.authenticator = LocalStudyAuthenticator(sessions)
        return app

    with TestClient(demo_app()) as client:
        seed(client, study, patient, sessions["submitter"][0], research)
    # Build a fresh graph driver after the temporary seeding client's lifespan ends.
    app = demo_app()
    web_env = os.environ.copy()
    for name in (
        "T1D_TEST_ADMIN_URL",
        "T1D_TEST_RUNTIME_PASSWORD",
        "T1D_MIGRATION_DATABASE_URL",
        "T1D_TEST_NEO4J_PASSWORD",
        "T1D_DEMO_ONNX_ROOT",
        "T1D_DEMO_ONNX_MANIFEST_SHA256",
    ):
        web_env.pop(name, None)
    web_env.update(
        NEXT_TELEMETRY_DISABLED="1",
        NEXT_PUBLIC_API_BASE_URL=f"http://127.0.0.1:{api_port}",
        T1D_ENABLE_MILESTONE_D_UI="1",
        T1D_ENABLE_AUTHORIZED_RESEARCH_UI="1",
        T1D_ENABLE_MEAL_MEMORY_UI=str(int(research)),
        T1D_ENABLE_FORECAST_UI=str(int(research)),
        T1D_ENABLE_EVIDENCE_REPORT_UI=str(int(research)),
        T1D_ENABLE_PERSONALIZATION_UI=str(int(research)),
        T1D_ENABLE_VISION_CANDIDATE_UI=str(int(vision is not None)),
    )
    process = subprocess.Popen(
        [
            "node",
            str(ROOT / "node_modules/next/dist/bin/next"),
            "dev",
            "--webpack",
            "--hostname",
            "127.0.0.1",
            "--port",
            str(web_port),
        ],
        cwd=ROOT / "apps/web",
        env=web_env,
    )
    try:
        print(f"\nSynthetic academic workspace at {origin}/research/milestone-d", flush=True)
        print(f"Study UUID  {study}\nPatient UUID  {patient}", flush=True)
        for role, (token, _principal) in sessions.items():
            print(f"{role.title()} credential  {token}", flush=True)
        print("Press Ctrl+C to stop and discard only this synthetic demo.", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=api_port, log_level="warning", access_log=False)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main() -> int:
    os.chdir(ROOT)
    try:
        if sys.argv[1:] == ["--serve"]:
            serve()
            return 0
        if len(sys.argv) != 1:
            raise ValueError("Use python scripts/academic_demo.py")
        verify_ports()
        if (
            subprocess.check_output(
                ["node", "-p", "process.versions.node.split('.')[0]"], text=True
            ).strip()
            != "24"
        ):
            raise ValueError("Select the locked Node 24 runtime")
        if not (ROOT / "node_modules/next/dist/bin/next").is_file():
            raise ValueError("Install the frontend with npm ci")
        return subprocess.call([sys.executable, "scripts/run_memory_tests.py", "--academic-demo"])
    except KeyboardInterrupt:
        return 130
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, KeyError) as error:
        print(
            f"Demo startup failed ({type(error).__name__}). Check prerequisites and local ports.",
            file=sys.stderr,
        )
        if isinstance(error, (ValueError, RuntimeError)):
            print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
