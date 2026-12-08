"""Opt-in real browser/Next.js/API/DB candidate smoke test."""

import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from urllib.request import urlopen
from uuid import uuid4

import pytest
import uvicorn
from fastapi import HTTPException, Request
from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.data.schemas import CGMInput
from t1d_api.db.models import ConsentRecord, Meal, NutritionRecord
from t1d_vision.candidate import CandidateRuntime, process_candidate
from t1d_vision.runtime import ProcessBudget

from .conftest import Case
from .test_vision_candidate import png


def delayed_processor(
    data: bytes,
    mime: str,
    root: str,
    operation: str,
    *,
    pin: str,
    slow_digest: bytes,
) -> dict[str, Any]:
    if hashlib.sha256(data).digest() == slow_digest:
        time.sleep(7)
    return process_candidate(data, mime, root, operation, pin=pin)


@pytest.mark.integration
def test_browser_candidate(case: Case, tmp_path: Path) -> None:
    config = {key: os.getenv("T1D_BROWSER_" + key.upper()) for key in ("driver", "chrome", "web")}
    bundle, photo = os.getenv("T1D_CANDIDATE_TEST_BUNDLE"), os.getenv("T1D_CANDIDATE_RESEARCH_JPEG")
    if not all(config.values()) or not bundle or not photo or not shutil.which("node"):
        pytest.skip(
            "Browser qualification requires Node 24, Playwright, Chrome and candidate inputs"
        )
    assert config["web"] and config["chrome"] and config["driver"]
    root = Path(bundle)
    pin = hashlib.sha256((root / "candidate.json").read_bytes()).hexdigest()
    web = Path(config["web"]).resolve()
    assert web.is_relative_to(Path("/private/tmp")), "Use an isolated web copy"
    app_origin = "http://127.0.0.1:3309"
    slow = tmp_path / "slow.png"
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (240, 50, 90)).save(buffer, format="PNG")
    slow.write_bytes(buffer.getvalue())
    runtime = CandidateRuntime(root, pin)
    runtime.budget = ProcessBudget(
        processor=partial(
            delayed_processor,
            pin=pin,
            slow_digest=hashlib.sha256(buffer.getvalue()).digest(),
        )
    )
    app = create_app(
        Settings(environment="test", cors_origins=[app_origin]),
        database=case.database,
        vision_candidate=runtime,
    )

    class Auth:
        async def authenticate(self, request: Request) -> Principal:
            if request.headers.get("authorization") != "Bearer browser-fixture":
                raise HTTPException(status_code=401)
            return case.principal

    app.dependency_overrides[get_authenticator] = Auth
    case.service.ingest(
        case.scope,
        case.principal,
        "cgm",
        [
            CGMInput.model_validate(
                {
                    "source_event_ref": "authorized-browser-cgm",
                    "event_time": "2020-01-01T12:00:00Z",
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": "2020-01-02T12:00:00Z",
                    },
                    "device_ref": "synthetic-meter",
                    "sensor_status": "valid",
                    "glucose_value": "105",
                    "glucose_unit": "mg/dL",
                }
            )
        ],
        "authorized-browser-cgm",
        uuid4(),
    )
    auth_png = tmp_path / "food.png"
    auth_png.write_bytes(png())
    invalid = tmp_path / "invalid.png"
    invalid.write_bytes(b"not a PNG")
    large = tmp_path / "large.png"
    with large.open("xb") as stream:
        stream.truncate(8 * 1024**2 + 1)
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        api = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            env = dict(os.environ, NEXT_PUBLIC_API_BASE_URL=api, NEXT_TELEMETRY_DISABLED="1")
            for enabled in ("0", "1"):
                for launch in range(2):
                    with (tmp_path / f"next-{enabled}-{launch}.log").open("w+") as log:
                        next_process = subprocess.Popen(
                            [
                                "node",
                                str(web / "node_modules/next/dist/bin/next"),
                                "dev",
                                "--webpack",
                                "--hostname",
                                "127.0.0.1",
                                "--port",
                                "3309",
                            ],
                            cwd=web / "apps/web",
                            env=dict(
                                env,
                                T1D_ENABLE_VISION_CANDIDATE_UI=enabled,
                                T1D_ENABLE_AUTHORIZED_RESEARCH_UI=enabled,
                            ),
                            stdout=log,
                            stderr=subprocess.STDOUT,
                        )
                        try:
                            for _ in range(100):
                                try:
                                    with urlopen(app_origin, timeout=5):
                                        pass
                                    time.sleep(0.25)
                                    if next_process.poll() is None:
                                        break
                                    raise OSError("Next.js stopped")
                                except OSError:
                                    if next_process.poll() is not None:
                                        log.seek(0)
                                        notice = log.read()
                                        if (
                                            launch == 0
                                            and "stopped to show the upgrade recommendation"
                                            in notice
                                        ):
                                            break
                                        pytest.fail(f"Isolated Next.js process stopped: {notice}")
                                    time.sleep(0.2)
                            else:
                                pytest.fail("Isolated Next.js failed to start")
                            if next_process.poll() is not None:
                                continue
                            subprocess.run(
                                ["node", "tests/integration/vision_candidate_browser.mjs"],
                                input=json.dumps(
                                    {
                                        **config,
                                        "enabled": enabled,
                                        "origin": app_origin,
                                        "api": api,
                                        "study": str(case.scope.study_id),
                                        "patient": str(case.scope.patient_id),
                                        "foreign": str(case.foreign_patient),
                                        "png": str(auth_png),
                                        "invalid": str(invalid),
                                        "slow": str(slow),
                                        "large": str(large),
                                        "photo": photo,
                                    }
                                ),
                                text=True,
                                check=True,
                                timeout=75,
                            )
                            history_config = dict(
                                config,
                                enabled=enabled,
                                origin=app_origin,
                                study=str(case.scope.study_id),
                                patient=str(case.scope.patient_id),
                                foreign=str(case.foreign_patient),
                            )
                            subprocess.run(
                                ["node", "tests/integration/authorized_history_browser.mjs"],
                                input=json.dumps(history_config),
                                text=True,
                                check=True,
                                timeout=40,
                            )
                            if enabled == "1":
                                with case.admin.begin() as connection:
                                    connection.execute(
                                        text("REVOKE INSERT ON audit_events FROM t1d_runtime")
                                    )
                                try:
                                    subprocess.run(
                                        [
                                            "node",
                                            "tests/integration/authorized_history_browser.mjs",
                                        ],
                                        input=json.dumps(dict(history_config, auditFailure=True)),
                                        text=True,
                                        check=True,
                                        timeout=40,
                                    )
                                finally:
                                    with case.admin.begin() as connection:
                                        connection.execute(
                                            text("GRANT INSERT ON audit_events TO t1d_runtime")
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
                                subprocess.run(
                                    ["node", "tests/integration/authorized_history_browser.mjs"],
                                    input=json.dumps(dict(history_config, revoked=True)),
                                    text=True,
                                    check=True,
                                    timeout=40,
                                )
                            break
                        except subprocess.CalledProcessError:
                            log.seek(0)
                            if (
                                launch == 0
                                and "stopped to show the upgrade recommendation" in log.read()
                            ):
                                continue
                            raise
                        finally:
                            next_process.terminate()
                            next_process.wait(timeout=15)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    with case.admin.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Meal)) == 0
        assert connection.scalar(select(func.count()).select_from(NutritionRecord)) == 0
