"""Actual browser, HTTP API, synthetic identity and migrated persistence."""

import hashlib
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.request import urlopen

import pytest
import uvicorn
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.db.models import ConsentRecord
from t1d_vision.candidate import CandidateRuntime

from .conftest import Case
from .test_memory import seed
from .test_milestone_d import CSV, seed_catalogue


@pytest.mark.integration
def test_milestone_d_browser(case: Case, tmp_path: Path) -> None:
    config = {key: os.getenv(f"T1D_BROWSER_{key.upper()}") for key in ("web", "chrome", "driver")}
    web = config["web"]
    if not web or not all(config.values()):
        pytest.skip("Requires a local disposable web copy, Chromium and Playwright")
    seed(case, count=1)
    root = Path(web).resolve()
    assert root.is_relative_to(Path("/private/tmp"))
    origin = "http://127.0.0.1:3317"
    bundle = os.getenv("T1D_CANDIDATE_TEST_BUNDLE")
    photo = os.getenv("T1D_CANDIDATE_RESEARCH_JPEG")
    candidate = None
    if bundle and photo:
        root_bundle = Path(bundle)
        pin = hashlib.sha256((root_bundle / "candidate.json").read_bytes()).hexdigest()
        candidate = CandidateRuntime(root_bundle, pin)
    app = create_app(
        Settings(environment="test", enable_milestone_d=True, cors_origins=[origin]),
        database=case.database,
        vision_candidate=candidate,
        enable_synthetic_memory=True,
        enable_synthetic_portions=True,
        enable_synthetic_forecasts=True,
        enable_synthetic_reports=True,
        enable_synthetic_personalization=True,
    )

    class Auth:
        async def authenticate(self, request: Request) -> Principal | None:
            if request.headers.get("authorization") == "Bearer milestone-d-test":
                return case.principal
            return None

    app.dependency_overrides[get_authenticator] = Auth
    with TestClient(app) as client:
        seeds = seed_catalogue(
            client,
            f"/api/v2/patients/{case.scope.patient_id}/milestone-d",
            {"X-Study-ID": str(case.scope.study_id), "Authorization": "Bearer milestone-d-test"},
        )
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        api = f"http://127.0.0.1:{listener.getsockname()[1]}"
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        with (tmp_path / "next.log").open("w+") as log:
            process = subprocess.Popen(
                [
                    "node",
                    str(root / "node_modules/next/dist/bin/next"),
                    "dev",
                    "--webpack",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    "3317",
                ],
                cwd=root / "apps/web",
                stdout=log,
                stderr=subprocess.STDOUT,
                env=dict(
                    os.environ,
                    NEXT_PUBLIC_API_BASE_URL=api,
                    NEXT_TELEMETRY_DISABLED="1",
                    T1D_ENABLE_MILESTONE_D_UI="1",
                    T1D_ENABLE_MEAL_MEMORY_UI="1",
                    T1D_ENABLE_FORECAST_UI="1",
                    T1D_ENABLE_EVIDENCE_REPORT_UI="1",
                    T1D_ENABLE_PERSONALIZATION_UI="1",
                    T1D_ENABLE_VISION_CANDIDATE_UI="1" if candidate is not None else "0",
                ),
            )
            try:
                for _ in range(100):
                    try:
                        with urlopen(origin, timeout=5):
                            break
                    except OSError:
                        if process.poll() is not None:
                            log.seek(0)
                            pytest.fail(f"Next.js failed to start: {log.read()}")
                        time.sleep(0.2)
                else:
                    pytest.fail("Next.js did not become ready")
                payload = {
                    **config,
                    **seeds,
                    "origin": origin,
                    "api": api,
                    "csv": CSV,
                    "candidatePhoto": photo if candidate is not None else None,
                    "study": str(case.scope.study_id),
                    "patient": str(case.scope.patient_id),
                }
                scenario = subprocess.run(
                    ["node", "tests/integration/milestone_d_browser.mjs"],
                    input=json.dumps(payload),
                    text=True,
                    check=True,
                    timeout=100,
                    stdout=subprocess.PIPE,
                )
                proofs = json.loads(scenario.stdout)
                assert len(proofs) == 2
                with case.admin.connect() as connection:
                    for proof in proofs:
                        actions = connection.execute(
                            text(
                                "SELECT action,id FROM audit_events "
                                "WHERE study_id=:study AND patient_id=:patient "
                                "AND actor_ref=:actor "
                                "AND resource_id=:manifest AND outcome='recorded' "
                                "AND id IN (:capture,:release)"
                            ),
                            proof
                            | {
                                "study": case.scope.study_id,
                                "patient": case.scope.patient_id,
                                "actor": str(case.scope.actor_id),
                            },
                        ).all()
                        assert {action: str(identity) for action, identity in actions} == {
                            "forecast_capture": proof["capture"],
                            "forecast_evidence_export": proof["release"],
                        }
                    assert (
                        connection.execute(
                            text(
                                "SELECT count(*) FROM event_revisions WHERE kind='meal' "
                                "AND provenance->'weighing_evidence'->0->>'source'="
                                "'synthetic:bench-scale'"
                            )
                        ).scalar_one()
                        == 2
                    )
                    for table, count in (
                        ("cgm_readings", 38),
                        ("meals", 3),
                        ("memory_retrieval_snapshots", 1),
                        ("forecast_manifests", 2),
                        ("personalization_journal", 1),
                    ):
                        assert (
                            connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
                            == count
                        )
                    assert (
                        connection.execute(
                            text(
                                "SELECT count(*) FROM audit_events "
                                "WHERE action='milestone_d_append'"
                            )
                        ).scalar_one()
                        == 15
                    )
                    forecast_audit = connection.execute(
                        text(
                            "SELECT action,count(*) FROM audit_events WHERE action IN "
                            "('forecast_capture','forecast_replay','forecast_evidence_export', "
                            "'research_evidence_report') "
                            "GROUP BY action"
                        )
                    ).tuples()
                    assert dict(forecast_audit.all()) == {
                        "forecast_capture": 2,
                        "forecast_replay": 1,
                        "forecast_evidence_export": 2,
                        "research_evidence_report": 2,
                    }
                with Session(case.admin) as session, session.begin():
                    session.add(
                        ConsentRecord(
                            study_id=case.scope.study_id,
                            patient_id=case.scope.patient_id,
                            version=2,
                            status="revoked",
                            effective_at=session.execute(
                                text("SELECT clock_timestamp()")
                            ).scalar_one(),
                            actor_id=case.scope.actor_id,
                            synthetic=True,
                        )
                    )
                subprocess.run(
                    ["node", "tests/integration/milestone_d_browser.mjs"],
                    input=json.dumps(
                        payload | {"revoked": True, "manifest": proofs[0]["manifest"]}
                    ),
                    text=True,
                    check=True,
                    timeout=30,
                )
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=15)
                server.should_exit = True
                thread.join(timeout=10)
