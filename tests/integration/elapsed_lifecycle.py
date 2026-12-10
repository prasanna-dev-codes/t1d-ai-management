"""Opt-in wall-clock extension of the disposable Chrome lifecycle."""

import hashlib
import json
import math
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from t1d_api.synthetic_forecast.manifest import ARTIFACT_SHA256
from t1d_api.synthetic_forecast.persistence import StoredForecast

from .conftest import Case


def write(directory: Path, name: str, payload: object) -> str:
    """Write atomically so an interrupted runner leaves the last complete record."""
    raw = (json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n").encode()
    temp = directory / (name + ".writing")
    with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
        output.write(raw)
    temp.replace(directory / name)
    return hashlib.sha256(raw).hexdigest()


def freeze(directory: Path, case: Case, actors: dict[str, str], source: dict[str, str]) -> str:
    assert directory.is_dir() and not (directory / "frozen.json").exists()
    return write(
        directory,
        "frozen.json",
        {
            "version": "cycle2-wall-clock-v1",
            "scenario": str(uuid4()),
            "study": case.scope.study_id,
            "patient": case.scope.patient_id,
            "actors": actors,
            **source,
            "profiles": ["persistence-v1", "linear-v1"],
            "artifact": ARTIFACT_SHA256,
            "features": "cgm12-five-minute-age-aware-v1",
            "preprocessing": "synthetic-research-grid5-fresh5-v2",
            "initial_values_mg_dl": list(range(100, 112)),
            "outcome_generation": "Continue authored +1 mg/dL per five minutes from 111",
            "observations": [
                {"offset_minutes": 5 * slot, "value_mg_dl": 111 + slot} for slot in range(1, 25)
            ],
            "horizons_minutes": [30, 60, 90, 120],
            "target_window_seconds": 150,
            "qualification": {
                "matches": 4,
                "candidate_mae_strictly_below_baseline": True,
                "minimum_coverage": 0.90,
            },
            "monitoring": "New candidate-profile reproduction on nonoverlapping 12-read window",
            "negative": ["early review", "early activation", "withdrawal after rollback"],
            "limitations": [
                "Engineered slope fixture; not representative performance",
                "Caller-declared opportunity; no preregistration claim",
                "Monitoring has no independently observed metrics under its contract",
            ],
        },
    )


def database_time(case: Case) -> datetime:
    with case.admin.connect() as connection:
        current: datetime = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
        return current


def wait_until(case: Case, target: datetime) -> None:
    while (remaining := (target - database_time(case)).total_seconds()) > 0:
        time.sleep(min(remaining, 30))


def run(
    directory: Path,
    case: Case,
    client: TestClient,
    lineage: dict[str, Any],
    frozen_digest: str,
) -> dict[str, Any]:
    raw = (directory / "frozen.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == frozen_digest
    spec = json.loads(raw)
    proofs = lineage["proofs"]
    with case.admin.connect() as connection:
        persisted = connection.execute(
            text("SELECT manifest,digest FROM forecast_manifests WHERE id IN (:a,:b)"),
            {"a": proofs[0]["manifest"], "b": proofs[1]["manifest"]},
        ).all()
        models = {}
        for row in persisted:
            model = StoredForecast.model_validate(row.manifest)
            assert model.digest() == row.digest
            models[model.inputs.model_profile] = model
        capture = models["persistence-v1"]
        proposed = models["linear-v1"]
        assert capture.inputs.cutoff == proposed.inputs.cutoff
        assert capture.inputs.readings == proposed.inputs.readings
        assert [row.value for row in capture.inputs.readings] == spec["initial_values_mg_dl"]
        assert capture.inputs.artifact_sha256 == proposed.inputs.artifact_sha256 == spec["artifact"]
        assert capture.sources == proposed.sources
        source = capture.sources[0]
        stream = connection.execute(
            text("SELECT stream_ref FROM event_revisions WHERE id=:id"),
            {"id": source.revision_id},
        ).scalar_one()
    cutoff = capture.inputs.cutoff
    ready = cutoff + timedelta(minutes=120, seconds=150)
    event_history: list[dict[str, Any]] = []
    progress: dict[str, Any] = {
        "stage": "waiting",
        "pid": os.getpid(),
        "frozen_sha256": frozen_digest,
        "cutoff": cutoff.isoformat(),
        "earliest_review": ready.isoformat(),
        "forecast_lineage": lineage,
        "observations": event_history,
    }

    def checkpoint(stage: str) -> None:
        progress.update(stage=stage, updated_at=database_time(case).isoformat())
        write(directory, "progress.json", progress)

    def header(actor: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer milestone-d-{actor}",
            "X-Study-ID": str(case.scope.study_id),
        }

    checkpoint("waiting")
    base = f"/api/v1/patients/{case.scope.patient_id}"
    journal = (
        f"/api/v2/patients/{case.scope.patient_id}/synthetic-personalization/"
        f"{lineage['candidateId']}"
    )
    for sample in spec["observations"]:
        offset = sample["offset_minutes"]
        observed = cutoff + timedelta(minutes=offset)
        wait_until(case, observed)
        recorded = database_time(case)
        key = f"elapsed-{spec['scenario']}-{offset}"
        correlation = str(uuid4())
        response = client.post(
            base + "/cgm-readings",
            headers=header("evaluator") | {"Idempotency-Key": key, "X-Correlation-ID": correlation},
            json={
                "readings": [
                    {
                        "source_event_ref": key,
                        "event_time": observed.isoformat(),
                        "provenance": {
                            "source_type": "synthetic",
                            "source_ref": source.source_ref,
                            "source_version": source.source_version,
                            "recorded_at": recorded.isoformat(),
                        },
                        "glucose_value": str(sample["value_mg_dl"]),
                        "glucose_unit": "mg/dL",
                        "sensor_status": "valid",
                        "device_ref": stream,
                    }
                ]
            },
        )
        assert response.status_code == 201, response.text
        result = response.json()
        [identity] = result["reading_ids"]
        with case.admin.connect() as connection:
            revision = connection.execute(
                text(
                    "SELECT event_time,recorded_at,available_at,source_ref,"
                    "source_version,stream_ref "
                    "FROM event_revisions WHERE id=:id AND patient_id=:patient AND study_id=:study"
                ),
                {"id": identity, "patient": case.scope.patient_id, "study": case.scope.study_id},
            ).one()
            assert revision.event_time == observed <= revision.recorded_at <= revision.available_at
            assert (revision.source_ref, revision.source_version, revision.stream_ref) == (
                source.source_ref,
                source.source_version,
                stream,
            )
        event_history.append(
            {
                "revision": identity,
                "offset": offset,
                "measured_at": observed.isoformat(),
                "recorded_at": recorded.isoformat(),
                "available_at": revision.available_at.isoformat(),
            }
        )
        checkpoint("observing")
    wait_until(case, ready)
    evaluated = client.post(
        journal + "/outcome-evaluation",
        headers=header("evaluator"),
        json=lineage["evaluation"],
    )
    assert evaluated.status_code == 200, evaluated.text
    entry = evaluated.json()
    report = entry["candidate"]["outcome_evaluation"]
    progress["evaluation"] = entry
    checkpoint("evaluated")
    assert entry["revision"] == 2
    assert report["matched"] == 4 and report["missing"] == 0
    exports = [
        client.post(
            base + f"/synthetic-forecasts/{proof['manifest']}/evidence", headers=header("test")
        )
        for proof in proofs
    ]
    recomputed = {}
    values = [slot["outcome"]["normalized_value"] for slot in report["slots"]]
    assert values == [117, 123, 129, 135]
    exact = {row["offset"]: row["revision"] for row in event_history}
    assert [slot["outcome"]["revision_id"] for slot in report["slots"]] == [
        exact[offset] for offset in spec["horizons_minutes"]
    ]
    for export, label in zip(exports, ("baseline", "candidate"), strict=True):
        assert export.status_code == 200
        points = export.json()["points"]
        errors = [p["glucose_mg_dl"] - y for p, y in zip(points, values, strict=True)]
        recomputed[label] = {
            "mae_mg_dl": mean(map(abs, errors)),
            "rmse_mg_dl": math.sqrt(mean(e * e for e in errors)),
            "bias_mg_dl": mean(errors),
            "interval_coverage": mean(
                p["lower_mg_dl"] <= y <= p["upper_mg_dl"]
                for p, y in zip(points, values, strict=True)
            ),
            "mean_interval_width_mg_dl": mean(p["upper_mg_dl"] - p["lower_mg_dl"] for p in points),
        }
        assert recomputed[label] == report[label]
    progress["recomputed_metrics"] = recomputed

    def transition(action: str, expected: int, **fields: Any) -> dict[str, Any]:
        response = client.post(
            journal + "/transitions",
            headers=header("reviewer"),
            json={"action": action, "expected_revision": expected, **fields},
        )
        assert response.status_code == 200, response.text
        revision: dict[str, Any] = response.json()
        assert revision["revision"] == expected + 1
        return revision

    if report["status"] != "criteria_satisfied":
        denied = client.post(
            journal + "/transitions",
            headers=header("reviewer"),
            json={"action": "approve", "expected_revision": 2},
        )
        assert denied.status_code == 409
        progress["transitions"] = [transition("reject", 2)]
        checkpoint("criteria-not-satisfied")
        return progress
    transitions = [transition("approve", 2), transition("activate_outcomes", 3)]
    progress["transitions"] = transitions
    checkpoint("active")
    monitor = client.post(
        base + "/synthetic-forecasts",
        headers=header("reviewer"),
        json={"version": "synthetic-forecast-v1", "profile": "linear-v1"},
    )
    assert monitor.status_code == 200 and monitor.json()["status"] == "forecast", monitor.text
    transitions.append(transition("monitor", 4, manifest_id=monitor.json()["manifest_id"]))
    transitions.append(transition("rollback", 5, rollback_reason="monitoring_concern"))
    assert transitions[-1]["candidate"]["state"] == "rolled_back"
    final = client.get(
        f"/api/v2/patients/{case.scope.patient_id}/milestone-d/research-evidence",
        headers=header("test"),
    )
    assert final.status_code == 200
    progress["research_report"] = final.json()["id"]
    progress["research_report_body"] = final.json()
    progress["research_report_audit"] = final.headers["X-Request-ID"]
    with case.admin.connect() as connection:
        records = connection.execute(
            text(
                "SELECT revision,actor_id,audit_id,payload FROM personalization_journal "
                "WHERE candidate_id=:candidate AND study_id=:study AND patient_id=:patient "
                "ORDER BY revision"
            ),
            {
                "candidate": lineage["candidateId"],
                "study": case.scope.study_id,
                "patient": case.scope.patient_id,
            },
        ).all()
        assert [r.revision for r in records] == list(range(1, 7))
        for record, released in zip(records[1:], [entry, *transitions], strict=True):
            assert record.payload == released["candidate"]
            assert str(record.actor_id) == released["actor_id"]
            assert str(record.audit_id) == released["audit_id"]
            assert (
                connection.execute(
                    text(
                        "SELECT count(*) FROM audit_events WHERE correlation_id=:audit "
                        "AND actor_ref=:actor "
                        "AND resource_id=:resource AND action='personalization_revision' "
                        "AND outcome='recorded'"
                    ),
                    {
                        "audit": record.audit_id,
                        "actor": str(record.actor_id),
                        "resource": lineage["candidateId"],
                    },
                ).scalar_one()
                == 1
            )
    checkpoint("rollback-verified")
    return progress
