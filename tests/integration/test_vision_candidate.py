"""Exercise the opt-in candidate through actual auth, audit, router, and worker."""

import hashlib
import io
import json
import os
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from t1d_api.app import create_app
from t1d_api.auth import Principal, get_authenticator
from t1d_api.config import Settings
from t1d_api.db.models import AuditEvent
from t1d_vision.candidate import CandidateRuntime, process_candidate
from t1d_vision.images import MAX_BYTES
from t1d_vision.runtime import ProcessBudget

from .conftest import Case


def png() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (96, 64), (210, 110, 30)).save(output, format="PNG")
    return output.getvalue()


def processor(data: bytes, mime: str, root: str, operation: str, *, pin: str) -> dict[str, Any]:
    if data == b"test-crash":
        os._exit(34)
    if data == b"test-delay":
        time.sleep(6)
    return process_candidate(data, mime, root, operation, pin=pin)


def timings(values: list[float]) -> dict[str, float | int | None]:
    return {
        "n": len(values),
        "p50_ms": statistics.median(values),
        "p95_ms": statistics.quantiles(values, n=100, method="inclusive")[94]
        if len(values) > 1
        else None,
    }


@pytest.mark.integration
def test_real_candidate_worker_and_transport(case: Case, tmp_path: Path) -> None:
    bundle = os.environ.get("T1D_CANDIDATE_TEST_BUNDLE")
    if not bundle:
        pytest.skip("Set T1D_CANDIDATE_TEST_BUNDLE for authorized real-artifact qualification")
    root = Path(bundle)
    pin = hashlib.sha256((root / "candidate.json").read_bytes()).hexdigest()
    reached = threading.Event()

    class Auth:
        async def authenticate(self, request: object) -> Principal:
            return case.principal

    class ObservableRuntime(CandidateRuntime):
        def analyze(self, data: bytes, mime: str, task: str, cancel: threading.Event | None = None):  # type: ignore[no-untyped-def]
            if data == b"test-delay":
                reached.set()
            return super().analyze(data, mime, task, cancel)

    candidate = ObservableRuntime(root, pin)
    app = create_app(
        Settings(environment="test"), database=case.database, vision_candidate=candidate
    )
    app.dependency_overrides[get_authenticator] = Auth
    path = f"/api/v2/patients/{case.scope.patient_id}/vision-candidate"
    legacy = f"/api/v1/patients/{case.scope.patient_id}/vision"
    headers = {"X-Study-ID": str(case.scope.study_id), "Content-Type": "image/png"}

    def run(
        client: TestClient, data: bytes, mime: str = "image/png", require_low: bool = False
    ) -> float:
        started = time.perf_counter()
        response = client.post(
            f"{path}/analyses", headers={**headers, "Content-Type": mime}, content=data
        )
        elapsed = (time.perf_counter() - started) * 1000
        assert response.status_code == 200, response.text
        output = response.json()
        assert (
            output["experimental"]
            and output["review_required"]
            and output["manual_selection_required"]
        )
        assert output["status"] == "abstained" and len(output["candidates"]) == 3
        assert output["model"]["preprocessing"] == "rgb-square224-eval-v1"
        assert output["reason_codes"][0] in {
            "MAPPING_REVIEW_REQUIRED",
            "AMBIGUOUS_CLASS",
            "UNMAPPED_CLASS",
        }
        if require_low:
            assert "LOW_CONFIDENCE" in output["reason_codes"]
        return elapsed

    with TestClient(app) as client:
        first = run(client, png())
        assert client.get(f"{legacy}/model", headers=headers).json()["available"] is False
        assert client.get(f"{path}/model", headers=headers).json()["available"] is True
        assert (
            client.post(f"{path}/analyses", headers=headers, content=b"garbage").status_code == 422
        )
        assert (
            client.post(
                f"{path}/analyses",
                headers={**headers, "Content-Length": str(MAX_BYTES + 1)},
                content=b"x",
            ).status_code
            == 413
        )
        assert (
            client.post(f"{path}/analyses", headers=headers, content=png()[:50]).status_code == 422
        )
        warm = [run(client, png()) for _ in range(12)]
        research = os.environ.get("T1D_CANDIDATE_RESEARCH_JPEG")
        research_ms = (
            [
                run(client, Path(research).read_bytes(), "image/jpeg", require_low=True)
                for _ in range(5)
            ]
            if research
            else []
        )
        unmapped = os.environ.get("T1D_CANDIDATE_UNMAPPED_JPEG")
        if unmapped:
            result = client.post(
                f"{path}/analyses",
                headers={**headers, "Content-Type": "image/jpeg"},
                content=Path(unmapped).read_bytes(),
            )
            assert result.status_code == 200
            payload = result.json()
            assert "UNMAPPED_CLASS" in payload["reason_codes"]
            assert payload["candidates"][0]["proposed_canonical_id"] is None
        candidate.budget = ProcessBudget(processor=partial(processor, pin=pin))
        assert (
            client.post(f"{path}/analyses", headers=headers, content=b"test-crash").status_code
            == 503
        )
        run(client, png())
        with ThreadPoolExecutor(max_workers=1) as executor:
            slow = executor.submit(
                client.post, f"{path}/analyses", headers=headers, content=b"test-delay"
            )
            assert reached.wait(3)
            assert (
                client.post(f"{path}/analyses", headers=headers, content=png()).status_code == 503
            )
            assert slow.result(timeout=12).status_code == 504
        run(client, png())
    with case.database.sessions.begin() as session:
        from t1d_api.db.session import authorize

        authorize(session, case.scope, False)
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "vision_analysis")
        ).all()
        assert any(event.resource_type == "vision" for event in events)
    tampered = tmp_path / "tampered"
    tampered.mkdir()
    for file in root.iterdir():
        if file.is_file():
            (tampered / file.name).write_bytes(file.read_bytes())
    graph = tampered / "candidate.onnx"
    graph.write_bytes(graph.read_bytes() + b"bad")
    other = create_app(
        Settings(environment="test"),
        database=case.database,
        vision_candidate=CandidateRuntime(tampered, pin),
    )
    with TestClient(other) as client:
        assert client.get(f"{path}/model", headers=headers).status_code == 401
    other.dependency_overrides[get_authenticator] = Auth
    with TestClient(other) as client:
        assert client.get(f"{path}/model", headers=headers).json()["available"] is False
        assert client.post(f"{path}/analyses", headers=headers, content=png()).status_code == 503

    cold = [first]
    for _ in range(3):
        other = create_app(
            Settings(environment="test"),
            database=case.database,
            vision_candidate=CandidateRuntime(root, pin),
        )
        other.dependency_overrides[get_authenticator] = Auth
        with TestClient(other) as client:
            cold.append(run(client, png()))
    report = os.environ.get("T1D_CANDIDATE_TIMINGS")
    if report:
        with Path(report).open("x") as stream:
            json.dump(
                dict(
                    first_per_app=timings(cold),
                    repeated_per_app=timings(warm),
                    research_jpeg=timings(research_ms) if research_ms else None,
                ),
                stream,
                indent=2,
            )
