"""Actual browser, HTTP API, synthetic identity and migrated persistence."""

import hashlib
import json
import os
import socket
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from uuid import uuid4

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
from t1d_api.synthetic_forecast.persistence import StoredForecast
from t1d_api.synthetic_forecast.receipts import ForecastReceipt
from t1d_vision.candidate import CandidateRuntime

from . import elapsed_lifecycle
from .browser_workspace import isolated_browser_workspace
from .conftest import Case
from .terminal_recovery import snapshot_and_verify
from .test_memory import seed
from .test_milestone_d import CSV, seed_catalogue
from .test_personalization_journal import delegate


@pytest.mark.integration
def test_milestone_d_browser(case: Case, tmp_path: Path) -> None:
    config = {key: os.getenv(f"T1D_BROWSER_{key.upper()}") for key in ("web", "chrome", "driver")}
    web = config["web"]
    if not web or not all(config.values()):
        pytest.skip("Requires a local disposable web copy, Chromium and Playwright")
    elapsed = os.getenv("T1D_ELAPSED_RUN")
    elapsed_root = Path(elapsed).resolve() if elapsed else None
    if elapsed_root is not None:
        assert elapsed_root.is_dir() and elapsed_root.stat().st_mode & 0o077 == 0
        case.principal = case.principal.model_copy(
            update={"expires_at": datetime.now(UTC) + timedelta(hours=6)}
        )
    seed(case, count=1)
    root = isolated_browser_workspace(web)
    browser_port = int(os.getenv("T1D_BROWSER_MILESTONE_D_PORT", "3317"))
    assert 1024 <= browser_port <= 65535
    origin = f"http://127.0.0.1:{browser_port}"
    bundle = os.getenv("T1D_CANDIDATE_TEST_BUNDLE")
    photo = os.getenv("T1D_CANDIDATE_RESEARCH_JPEG")
    candidate = None
    artifact_pin = None
    if bundle and photo:
        root_bundle = Path(bundle)
        pin = hashlib.sha256((root_bundle / "candidate.json").read_bytes()).hexdigest()
        candidate = CandidateRuntime(root_bundle, pin)
        artifact_pin = pin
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

    custodian, custody_principal = delegate(case)
    evaluator, evaluator_principal = delegate(case)
    reviewer, reviewer_principal = delegate(case)
    principals = {
        "Bearer milestone-d-test": case.principal,
        "Bearer milestone-d-custody": custody_principal,
        "Bearer milestone-d-evaluator": evaluator_principal,
        "Bearer milestone-d-reviewer": reviewer_principal,
    }

    actors = {
        "submitter": str(case.scope.actor_id),
        "custodian": str(custodian.actor_id),
        "evaluator": str(evaluator.actor_id),
        "reviewer": str(reviewer.actor_id),
    }
    source = {
        key: subprocess.check_output(["git", "rev-parse", ref], cwd=root, text=True).strip()
        for key, ref in (("commit", "HEAD"), ("tree", "HEAD^{tree}"))
    }
    recovery = elapsed_root is not None or os.getenv("T1D_TERMINAL_RECOVERY") == "1"
    specification_root = elapsed_root or (tmp_path if recovery else None)
    frozen_digest = (
        elapsed_lifecycle.freeze(
            specification_root,
            case,
            actors,
            source,
        )
        if specification_root is not None
        else None
    )

    class Auth:
        async def authenticate(self, request: Request) -> Principal | None:
            return principals.get(request.headers.get("authorization", ""))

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
                    str(browser_port),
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
                lineage = json.loads(scenario.stdout)
                proofs = lineage["proofs"]
                assert len(proofs) == 2
                with case.admin.connect() as connection:
                    for proof in proofs:
                        actions = connection.execute(
                            text(
                                "SELECT action,id,actor_ref FROM audit_events "
                                "WHERE study_id=:study AND patient_id=:patient "
                                "AND resource_id=:manifest AND outcome='recorded' "
                                "AND id IN (:capture,:release)"
                            ),
                            proof
                            | {"study": case.scope.study_id, "patient": case.scope.patient_id},
                        ).all()
                        assert {
                            action: (str(identity), actor) for action, identity, actor in actions
                        } == {
                            "forecast_capture": (proof["capture"], str(case.scope.actor_id)),
                            "forecast_evidence_export": (proof["release"], str(custodian.actor_id)),
                        }
                        stored = connection.execute(
                            text(
                                "SELECT manifest,digest,captured_at,expires_at "
                                "FROM forecast_manifests "
                                "WHERE id=:manifest AND study_id=:study AND patient_id=:patient"
                            ),
                            proof
                            | {"study": case.scope.study_id, "patient": case.scope.patient_id},
                        ).one()
                        assert (
                            StoredForecast.model_validate(stored.manifest).digest() == stored.digest
                        )
                        assert stored.digest == proof["manifest_sha256"]
                        receipt_row = connection.execute(
                            text(
                                "SELECT payload,digest FROM synthetic_forecast_receipts "
                                "WHERE id=:id AND study_id=:study AND patient_id=:patient"
                            ),
                            {
                                "id": proof["receipt"],
                                "study": case.scope.study_id,
                                "patient": case.scope.patient_id,
                            },
                        ).one()
                        receipt = ForecastReceipt.model_validate(receipt_row.payload)
                        assert receipt.digest() == receipt_row.digest
                        assert str(receipt.manifest_id) == proof["manifest"]
                        assert receipt.manifest_sha256 == stored.digest
                        assert receipt.result_sha256 == proof["result_sha256"]
                        assert receipt.artifact_sha256 == proof["artifact_sha256"]
                        assert receipt.custodian_id == custodian.actor_id
                        assert str(receipt.opportunity_id) == lineage["opportunity"]
                        assert receipt.export_audit_at <= receipt.committed_release_observed_at
                        assert receipt.committed_release_observed_at <= receipt.received_at
                        assert stored.captured_at <= receipt.export_audit_at
                        assert receipt.received_at < stored.expires_at
                        assert (
                            connection.execute(
                                text(
                                    "SELECT count(*) FROM audit_events "
                                    "WHERE action='forecast_receipt' "
                                    "AND actor_ref=:actor AND resource_id=:receipt "
                                    "AND correlation_id=:receipt_audit AND outcome='recorded'"
                                ),
                                proof | {"actor": str(custodian.actor_id)},
                            ).scalar_one()
                            == 1
                        )
                    journal_payload = connection.execute(
                        text(
                            "SELECT payload FROM personalization_journal WHERE candidate_id=:id "
                            "AND actor_id=:actor AND study_id=:study AND patient_id=:patient"
                        ),
                        {
                            "id": lineage["candidateId"],
                            "actor": case.scope.actor_id,
                            "study": case.scope.study_id,
                            "patient": case.scope.patient_id,
                        },
                    ).scalar_one()
                    assert journal_payload["state"] == "registered"
                    assert journal_payload["baseline"]["manifest_id"] == proofs[0]["manifest"]
                    assert journal_payload["candidate"]["manifest_id"] == proofs[1]["manifest"]
                    assert "outcome_evaluation" not in journal_payload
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
                        ("forecast_manifests", 3),
                        ("synthetic_forecast_receipts", 2),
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
                        "forecast_capture": 3,
                        "forecast_replay": 1,
                        "forecast_evidence_export": 3,
                        "research_evidence_report": 2,
                    }
                observed_lifecycle = None
                if elapsed_root is not None and frozen_digest is not None:
                    with TestClient(app) as client:
                        observed_lifecycle = elapsed_lifecycle.run(
                            elapsed_root, case, client, lineage, frozen_digest
                        )
                with Session(case.admin) as session, session.begin():
                    revocation_id = uuid4()
                    session.add(
                        ConsentRecord(
                            id=revocation_id,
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
                denied = subprocess.run(
                    ["node", "tests/integration/milestone_d_browser.mjs"],
                    stdout=subprocess.PIPE,
                    input=json.dumps(
                        payload
                        | {
                            "revoked": True,
                            "manifest": proofs[0]["manifest"],
                            "candidateId": lineage["candidateId"],
                            "evaluation": lineage["evaluation"],
                        }
                    ),
                    text=True,
                    check=True,
                    timeout=30,
                )
                with case.admin.connect() as connection:
                    assert connection.execute(
                        text(
                            "SELECT count(*) FROM audit_events "
                            "WHERE action='forecast_evidence_export'"
                        ),
                    ).scalar_one() == (5 if observed_lifecycle is not None else 3)
                    assert (
                        connection.execute(
                            text(
                                "SELECT status FROM consent_records WHERE id=:id "
                                "AND study_id=:study AND patient_id=:patient"
                            ),
                            {
                                "id": revocation_id,
                                "study": case.scope.study_id,
                                "patient": case.scope.patient_id,
                            },
                        ).scalar_one()
                        == "revoked"
                    )
                    evidence = {
                        "version": "cycle2-online-pending-scenario-v1",
                        "scenario": str(uuid4()),
                        "evidence_mode": "disposable-online-synthetic",
                        "study": str(case.scope.study_id),
                        "patient": str(case.scope.patient_id),
                        "actors": actors,
                        "lineage": lineage,
                        "consent_revocation": str(revocation_id),
                        "migration": connection.execute(
                            text("SELECT version_num FROM alembic_version")
                        ).scalar_one(),
                        **source,
                        "limitations": ["Outcome window open; no evaluation or activation claimed"],
                    }
                    scope_args = {"study": case.scope.study_id, "patient": case.scope.patient_id}

                    def scoped_rows(query: str) -> list[dict[str, object]]:
                        return [
                            dict(row)
                            for row in connection.execute(
                                text(query + " WHERE study_id=:study AND patient_id=:patient"),
                                scope_args,
                            ).mappings()
                        ]

                    denial_receipts = json.loads(denied.stdout)
                    assert all(
                        row["status"] == 404 and row["correlation"]
                        for row in denial_receipts.values()
                    )
                    audit_rows = scoped_rows(
                        "SELECT id,actor_ref,action,resource_id,resource_revision,outcome,"
                        "reason_code,correlation_id,created_at FROM audit_events"
                    )
                    successful = {
                        str(row["correlation_id"])
                        for row in audit_rows
                        if row["outcome"] == "recorded"
                    }
                    assert not any(
                        row["correlation"] in successful for row in denial_receipts.values()
                    )
                    evidence["database_assertions"] = {
                        "event_revisions": scoped_rows(
                            "SELECT id,kind,source_ref,source_version,revision,supersedes_id,"
                            "event_time,recorded_at,available_at FROM event_revisions"
                        ),
                        "food_and_nutrient_revisions": scoped_rows(
                            "SELECT id,kind,identity,revision,supersedes_id FROM food_references"
                        ),
                        "patient_extension_revisions": scoped_rows(
                            "SELECT id,kind,identity,revision,supersedes_id FROM patient_extensions"
                        ),
                        "memory_snapshots": scoped_rows(
                            "SELECT id,digest,captured_at FROM memory_retrieval_snapshots"
                        ),
                        "consent_revisions": scoped_rows(
                            "SELECT id,version,status,effective_at,actor_id FROM consent_records"
                        ),
                        "scoped_audits": audit_rows,
                        "denied_requests": denial_receipts,
                    }
                    evidence["withdrawal_provenance"] = {
                        "mode": "synthetic fixture insert",
                        "dedicated_application_withdrawal_audit": None,
                        "denial_proof": "HTTP correlation and absence of successful audit",
                    }
                    evidence["food_artifact_manifest_sha256"] = artifact_pin
                    if observed_lifecycle and observed_lifecycle.get("research_report"):
                        assert any(
                            row["action"] == "research_evidence_report"
                            and str(row["resource_id"]) == observed_lifecycle["research_report"]
                            and row["outcome"] == "recorded"
                            for row in audit_rows
                        )
                assert len(set(evidence["actors"].values())) == 4
                if recovery:
                    directory = (elapsed_root or tmp_path) / "terminal-recovery"
                    evidence["database_recovery"] = snapshot_and_verify(case, directory)
                    assert specification_root is not None and frozen_digest is not None
                    specification = (specification_root / "frozen.json").read_bytes()
                    assert hashlib.sha256(specification).hexdigest() == frozen_digest
                    frozen = json.loads(specification)
                    assert all(
                        frozen[key] == evidence[key]
                        for key in ("study", "patient", "actors", "commit", "tree")
                    )
                    evidence["scenario"] = frozen["scenario"]
                    evidence["frozen_sha256"] = frozen_digest
                (tmp_path / "scenario-evidence.json").write_text(
                    json.dumps(evidence, indent=2, default=str)
                )
                if elapsed_root is not None and observed_lifecycle is not None:
                    evidence.update(
                        version="cycle2-wall-clock-v2",
                        scenario=json.loads((elapsed_root / "frozen.json").read_bytes())[
                            "scenario"
                        ],
                        limitations=[
                            "Engineered synthetic fixture. Monitoring reproduces without outcomes."
                        ],
                        lifecycle=observed_lifecycle,
                    )
                    elapsed_lifecycle.write(elapsed_root, "scenario-evidence.json", evidence)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=15)
                server.should_exit = True
                thread.join(timeout=10)
