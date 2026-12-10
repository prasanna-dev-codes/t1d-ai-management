"""Check exported Gate H facts against the independently restored inventory."""

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from t1d_api.synthetic_forecast.input_manifest import reproduce_forecast
from t1d_api.synthetic_forecast.outcomes import MATCH_WINDOW, OutcomeEvaluation
from t1d_api.synthetic_forecast.persistence import StoredForecast
from t1d_api.synthetic_forecast.receipts import ForecastReceipt
from t1d_memory.episodes import canonical_hash


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def instant(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    require(result.utcoffset() is not None, "Unqualified clock")
    return result


def exact(rows: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
    matches = [row for row in rows if all(row.get(key) == value for key, value in fields.items())]
    require(len(matches) == 1, "Missing, duplicated, or mismatched database evidence")
    return matches[0]


def verify_terminal(specification: bytes, evidence: dict[str, Any], *, complete: bool) -> None:
    frozen = json.loads(specification)
    for key in ("scenario", "study", "patient", "actors", "commit", "tree"):
        require(frozen[key] == evidence[key], f"Frozen {key} mismatch")
    require(
        hashlib.sha256(specification).hexdigest() == evidence["frozen_sha256"],
        "Frozen specification digest mismatch",
    )
    actors = evidence["actors"]
    require(
        set(actors) == {"submitter", "custodian", "evaluator", "reviewer"}
        and len(set(actors.values())) == 4,
        "Actor separation",
    )
    scope = {"study_id": evidence["study"], "patient_id": evidence["patient"]}
    recovery = evidence["database_recovery"]
    require(recovery["restore_verified"] is True, "Independent database restore missing")
    rows = recovery["inventory"]
    exact(rows["research_studies"], id=scope["study_id"], synthetic=True)
    exact(rows["patients"], id=scope["patient_id"], study_id=scope["study_id"])
    for table in (
        "consent_records",
        "access_grants",
        "event_revisions",
        "outbox_events",
        "food_references",
        "meal_components",
        "nutrition_records",
        "patient_extensions",
        "memory_episodes",
        "memory_retrieval_snapshots",
        "forecast_manifests",
        "synthetic_forecast_receipts",
        "personalization_journal",
    ):
        require(bool(rows[table]), f"Missing {table} inventory")
        require(
            all(all(row[key] == value for key, value in scope.items()) for row in rows[table]),
            f"Foreign {table} evidence",
        )
    for kind in ("delivery", "product", "context", "profile"):
        require(
            any(row["kind"] == kind for row in rows["patient_extensions"])
            or any(row["kind"] == kind for row in rows["food_references"]),
            f"Missing {kind} evidence",
        )

    audits = rows["audit_events"]
    consent = exact(rows["consent_records"], version=1, status="granted", synthetic=True)
    revoke = exact(
        rows["consent_records"],
        id=evidence["consent_revocation"],
        version=2,
        status="revoked",
        synthetic=True,
        actor_id=actors["submitter"],
    )
    require(
        max(row["version"] for row in rows["consent_records"]) == revoke["version"],
        "Terminal consent is not revoked",
    )
    for control in (consent, revoke):
        exact(
            audits,
            **scope,
            action="control_change",
            resource_type="consent_records",
            resource_id=control["id"],
            resource_revision=control["version"],
            actor_ref=control["actor_id"],
            outcome="recorded",
            reason_code="CONTROL_CHANGE",
        )
    withdrawal = exact(
        audits,
        **scope,
        action="control_change",
        resource_type="consent_records",
        resource_id=revoke["id"],
    )
    start = instant(evidence["denial_started_at"])
    stop = instant(evidence["denial_completed_at"])
    require(
        instant(revoke["effective_at"]) <= instant(withdrawal["created_at"]) <= start <= stop,
        "Withdrawal and denial order",
    )
    require(
        not any(
            row["outcome"] == "recorded"
            and row["action"] != "control_change"
            and instant(row["created_at"]) >= instant(withdrawal["created_at"])
            for row in audits
        ),
        "Successful protected operation after withdrawal",
    )
    denials = evidence["denials"]
    require(set(denials) == {"export", "evaluation"}, "Required denial missing")
    require(len({item["correlation"] for item in denials.values()}) == 2, "Duplicate denial")
    for operation, role in (("export", "submitter"), ("evaluation", "evaluator")):
        denied = denials[operation]
        require(denied["status"] == 404 and UUID(denied["correlation"]).version == 4, "HTTP denial")
        exact(audits, correlation_id=denied["correlation"])
        row = exact(
            audits,
            correlation_id=denied["correlation"],
            action="rejected",
            outcome="rejected",
            reason_code="RESOURCE_UNAVAILABLE",
            resource_type="history",
            actor_ref=actors[role],
            study_id=None,
            patient_id=None,
            resource_id=None,
            resource_revision=None,
        )
        require(start <= instant(row["created_at"]) <= stop, "Denial audit clock")

    lineage = evidence["lineage"]
    releases = lineage["proofs"]
    require(
        len(releases)
        == len({proof["manifest"] for proof in releases})
        == len({proof["receipt"] for proof in releases})
        == 2,
        "Forecast or receipt pair mismatch",
    )
    cutoff = None
    sources = None
    for proof, profile in zip(releases, frozen["profiles"], strict=True):
        manifest = exact(
            rows["forecast_manifests"], id=proof["manifest"], digest=proof["manifest_sha256"]
        )
        model = StoredForecast.model_validate(manifest["manifest"])
        receipt_row = exact(rows["synthetic_forecast_receipts"], id=proof["receipt"])
        receipt = ForecastReceipt.model_validate(receipt_row["payload"])
        require(
            model.digest() == manifest["digest"]
            and receipt.digest() == receipt_row["digest"]
            and str(model.inputs.id)
            == str(receipt.manifest_id)
            == receipt_row["manifest_id"]
            == proof["manifest"]
            and str(model.inputs.actor_id) == actors["submitter"]
            and str(receipt.id) == proof["receipt"]
            and str(receipt.custodian_id) == receipt_row["custodian_id"] == actors["custodian"]
            and str(receipt.opportunity_id) == lineage["opportunity"]
            and model.inputs.model_profile == receipt.profile == profile
            and model.inputs.artifact_sha256 == receipt.artifact_sha256 == frozen["artifact"]
            and receipt.manifest_sha256 == manifest["digest"]
            and receipt.result_sha256 == proof["result_sha256"] == model.inputs.result_sha256
            and [point.value for point in model.inputs.readings] == frozen["initial_values_mg_dl"]
            and {point.id for point in model.inputs.readings}
            == {binding.revision_id for binding in model.sources},
            "Pinned forecast, artifact or receipt identity",
        )
        reproduce_forecast(model.inputs, model.inputs.digest())
        require(
            model.inputs.cutoff == receipt.input_cutoff == instant(manifest["captured_at"])
            and receipt.measurement_anchor
            < receipt.input_cutoff
            <= receipt.capture_audit_at
            <= receipt.export_audit_at
            <= receipt.committed_release_observed_at
            <= receipt.received_at
            < model.inputs.cutoff + timedelta(minutes=30)
            and receipt.received_at < start
            and receipt.received_at < receipt.expires_at,
            "Receipt, expiry or capture clock",
        )
        for actor in actors.values():
            grant = exact(
                rows["access_grants"], actor_id=actor, revoked=False, can_read=True, can_write=True
            )
            require(
                instant(grant["created_at"])
                <= model.inputs.cutoff
                < start
                < instant(grant["valid_until"]),
                "Actor grant does not span the governed run",
            )
        require(instant(consent["effective_at"]) <= model.inputs.cutoff, "Original consent clock")
        for binding in model.sources:
            exact(
                rows["data_sources"],
                study_id=scope["study_id"],
                source_ref=binding.source_ref,
                source_version=binding.source_version,
                approved=True,
            )
            exact(
                rows["event_revisions"],
                id=str(binding.revision_id),
                kind="cgm",
                source_ref=binding.source_ref,
                source_version=binding.source_version,
            )
        exact(
            audits,
            **scope,
            id=proof["capture"],
            action="forecast_capture",
            outcome="recorded",
            resource_id=proof["manifest"],
            actor_ref=actors["submitter"],
        )
        exact(
            audits,
            **scope,
            id=proof["release"],
            action="forecast_evidence_export",
            outcome="recorded",
            resource_id=proof["manifest"],
            actor_ref=actors["custodian"],
        )
        exact(
            audits,
            **scope,
            correlation_id=proof["receipt_audit"],
            action="forecast_receipt",
            outcome="recorded",
            resource_id=proof["receipt"],
            actor_ref=actors["custodian"],
        )
        require(
            (cutoff is None or cutoff == model.inputs.cutoff)
            and (sources is None or sources == model.sources),
            "Forecast pair does not share a committed input snapshot",
        )
        cutoff, sources = model.inputs.cutoff, model.sources

    report = evidence["research_report"]
    require(canonical_hash(report) == evidence["report_sha256"], "Research report digest")
    ids = {row["id"] for table in ("event_revisions", "patient_extensions") for row in rows[table]}
    require(
        bool(report["evidence_revision_ids"]) and set(report["evidence_revision_ids"]) <= ids,
        "Research report references unavailable or foreign revisions",
    )
    exact(
        audits,
        **scope,
        action="research_evidence_report",
        resource_id=report["id"],
        outcome="recorded",
        actor_ref=actors["submitter"],
        correlation_id=evidence["report_audit"],
    )
    journal = sorted(rows["personalization_journal"], key=lambda row: row["revision"])
    require(
        [row["revision"] for row in journal] == list(range(1, 7 if complete else 2)),
        "Journal completeness",
    )
    for row, state, role in zip(
        journal,
        ("registered", "evaluated", "approved", "active", "active", "rolled_back"),
        ("submitter", "evaluator", "reviewer", "reviewer", "reviewer", "reviewer"),
        strict=False,
    ):
        require(
            row["candidate_id"] == lineage["candidateId"]
            and row["payload"]["state"] == state
            and row["actor_id"] == actors[role],
            "Journal scope, state or actor",
        )
        exact(
            audits,
            **scope,
            action="personalization_revision",
            outcome="recorded",
            correlation_id=row["audit_id"],
            resource_id=lineage["candidateId"],
            resource_revision=row["revision"],
            actor_ref=actors[role],
        )

    if complete:
        if cutoff is None:
            raise ValueError("Committed forecast cutoff missing")
        lifecycle = evidence["lifecycle"]
        require(lifecycle["stage"] == "rollback-verified", "Full lifecycle is incomplete")
        payload = journal[1]["payload"]
        evaluated = OutcomeEvaluation.model_validate(payload["outcome_evaluation"])
        require(
            evaluated.digest() == payload["outcome_report_sha256"]
            and evaluated.status == "criteria_satisfied"
            and evaluated.matched == 4
            and evaluated.missing == 0
            and str(evaluated.evaluator) == actors["evaluator"]
            and str(evaluated.candidate_id) == lineage["candidateId"]
            and str(evaluated.opportunity_id) == lineage["opportunity"]
            and str(evaluated.baseline_receipt) == releases[0]["receipt"]
            and str(evaluated.candidate_receipt) == releases[1]["receipt"]
            and evaluated.outcome_cutoff >= cutoff + timedelta(minutes=120) + MATCH_WINDOW,
            "Independent outcome evaluation or digest",
        )
        observations = lifecycle["observations"]
        require(
            [row["offset"] for row in observations] == list(range(5, 121, 5))
            and len({row["revision"] for row in observations}) == 24,
            "Observation schedule or distinctness",
        )
        for observation in observations:
            revision = exact(rows["event_revisions"], id=observation["revision"], kind="cgm")
            require(
                instant(revision["event_time"])
                == cutoff + timedelta(minutes=observation["offset"])
                <= instant(revision["recorded_at"])
                <= instant(revision["available_at"])
                <= evaluated.outcome_cutoff,
                "Observation chronology",
            )
        require(
            [str(slot.outcome.revision_id) for slot in evaluated.slots if slot.outcome]
            == [
                row["revision"]
                for row in observations
                if row["offset"] in frozen["horizons_minutes"]
            ],
            "Exact evaluated revision membership",
        )
        for slot in evaluated.slots:
            if slot.outcome is None:
                raise ValueError("Matched outcome is missing")
            outcome = slot.outcome
            event = exact(rows["event_revisions"], id=str(outcome.revision_id), kind="cgm")
            measurement = exact(rows["cgm_readings"], id=str(outcome.revision_id))
            require(
                outcome.measured_at == instant(event["event_time"])
                and outcome.recorded_at == instant(event["recorded_at"])
                and outcome.available_at == instant(event["available_at"])
                and outcome.source_ref == event["source_ref"]
                and outcome.source_version == event["source_version"]
                and outcome.original_unit == measurement["glucose_unit"] == "mg/dL"
                and outcome.normalized_value == float(measurement["glucose_value"]),
                "Evaluated outcome differs from the restored canonical reading",
            )
        require(
            len(journal[4]["payload"]["monitors"]) == 1
            and journal[5]["payload"]["monitors"] == journal[4]["payload"]["monitors"]
            and instant(journal[5]["recorded_at"]) < evaluated.expires_at,
            "Later reproduction monitoring or timely rollback",
        )
