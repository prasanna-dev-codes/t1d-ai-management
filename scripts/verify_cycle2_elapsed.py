"""Verify the protected Cycle 2 export against frozen inputs and the custody database copy."""

import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Any


def require(condition: bool, label: str) -> None:
    if not condition:
        raise ValueError(label)


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def instant(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    require(result.utcoffset() is not None, "Timestamp must be timezone-aware")
    return result


def verify(directory: Path, artifact: Path) -> dict[str, object]:
    def load(name: str) -> dict[str, Any]:
        value: dict[str, Any] = json.loads((directory / name).read_bytes())
        return value

    require((directory / "exit-code").read_text().strip() == "0", "Runner exit code")
    require("1 passed" in (directory / "run.log").read_text(), "Runner regression log")
    frozen = load("frozen.json")
    progress = load("progress.json")
    terminal = load("scenario-evidence.json")
    archive = load("initial-custody-db.json")
    artifact_raw = artifact.read_bytes()
    version = hashlib.sha256(artifact_raw).hexdigest()
    require(version == frozen["artifact"], "Pinned artifact bytes")
    profiles = {m["profile"]: m for m in json.loads(artifact_raw)["models"]}
    require(progress == terminal["lifecycle"], "Progress and terminal lifecycle differ")
    require(progress["stage"] == "rollback-verified", "Missing rollback checkpoint")
    require(
        progress["frozen_sha256"]
        == hashlib.sha256((directory / "frozen.json").read_bytes()).hexdigest(),
        "Frozen specification digest",
    )
    study, patient = terminal["study"], terminal["patient"]
    actors = terminal["actors"]
    require((study, patient) == (frozen["study"], frozen["patient"]), "Frozen scope mismatch")
    require(len(actors) == len(set(actors.values())) == 4, "Actor separation")
    require(set(actors.values()) == set(frozen["actors"].values()), "Frozen actor identities")
    by_id = {row["payload"]["id"]: row for row in archive["receipts"]}
    manifests = {row["manifest"]["inputs"]["id"]: row for row in archive["forecasts"]}
    audits = {row["id"]: row for row in archive["audits"]}
    lineage = terminal["lineage"]
    require(lineage == progress["forecast_lineage"], "Forecast lineage mismatch")
    require(len(lineage["proofs"]) == len(by_id) == 2, "Expected two distinct receipts")
    [registration] = archive["registration"]
    require(
        registration["revision"] == 1
        and registration["payload"]["identity"] == lineage["candidateId"]
        and (registration["study_id"], registration["patient_id"]) == (study, patient)
        and registration["actor_id"] == actors["submitter"]
        and registration["payload"]["state"] == "registered",
        "Persisted registration scope, identity or actor",
    )
    cutoff = instant(progress["cutoff"])
    earliest = cutoff + timedelta(minutes=120, seconds=frozen["target_window_seconds"])
    require(instant(progress["earliest_review"]) == earliest, "Review time gate mismatch")
    receipts = []
    for label, proof in zip(("baseline", "candidate"), lineage["proofs"], strict=True):
        stored = manifests[proof["manifest"]]
        bound = stored["manifest"]["inputs"]
        receipt_row = by_id[proof["receipt"]]
        receipt = receipt_row["payload"]
        receipts.append(receipt)
        capture, export = audits[proof["capture"]], audits[proof["release"]]
        require(
            digest(stored["manifest"])
            == stored["digest"]
            == proof["manifest_sha256"]
            == receipt["manifest_sha256"]
            and digest(receipt) == receipt_row["digest"],
            "Stored manifest or receipt digest",
        )
        require(
            receipt["manifest_id"]
            == capture["resource_id"]
            == export["resource_id"]
            == proof["manifest"]
            == registration["payload"][label]["manifest_id"]
            and receipt["result_sha256"] == proof["result_sha256"] == bound["result_sha256"]
            and receipt["artifact_sha256"] == proof["artifact_sha256"] == version
            and receipt["opportunity_id"] == lineage["opportunity"],
            "Forecast, artifact, receipt or opportunity linkage",
        )
        for row in (receipt, bound, capture, export):
            require((row["study_id"], row["patient_id"]) == (study, patient), "Custody scope")
        require(
            receipt["custodian_id"] == export["actor_ref"] == actors["custodian"]
            and capture["actor_ref"] == bound["actor_id"] == actors["submitter"]
            and capture["action"] == "forecast_capture"
            and export["action"] == "forecast_evidence_export"
            and capture["outcome"] == export["outcome"] == "recorded"
            and receipt["capture_audit_id"] == capture["id"]
            and receipt["export_audit_id"] == export["id"],
            "Independent committed custody audits",
        )
        require(
            instant(receipt["capture_audit_at"]) == instant(capture["created_at"])
            and instant(receipt["export_audit_at"]) == instant(export["created_at"])
            and instant(receipt["measurement_anchor"])
            <= cutoff
            == instant(receipt["input_cutoff"])
            <= instant(receipt["capture_audit_at"])
            <= instant(receipt["export_audit_at"])
            <= instant(receipt["committed_release_observed_at"])
            <= instant(receipt["received_at"])
            <= instant(receipt["scheduled_at"]) + timedelta(minutes=3)
            and instant(receipt["received_at"]) < cutoff + timedelta(minutes=30),
            "Receipt temporal order or deadline",
        )
        require(
            any(
                row["action"] == "forecast_receipt"
                and row["resource_id"] == receipt["id"]
                and row["actor_ref"] == actors["custodian"]
                and row["outcome"] == "recorded"
                and row["correlation_id"] == proof["receipt_audit"]
                for row in audits.values()
            ),
            "Persisted receipt audit absent",
        )
    last_receipt = max(instant(row["received_at"]) for row in receipts)
    observations = progress["observations"]
    require(len(observations) == len(frozen["observations"]) == 24, "All observations required")
    for row, expected in zip(observations, frozen["observations"], strict=True):
        require(
            row["offset"] == expected["offset_minutes"]
            and cutoff + timedelta(minutes=row["offset"])
            == instant(row["measured_at"])
            <= instant(row["recorded_at"])
            <= instant(row["available_at"]),
            "Observation committed chronology",
        )
    entry = progress["evaluation"]
    report = entry["candidate"]["outcome_evaluation"]
    require(
        entry["revision"] == 2
        and entry["actor_id"] == report["evaluator"] == actors["evaluator"]
        and report["id"]
        and report["candidate_id"] == lineage["candidateId"]
        and report["audit_correlation_id"] == entry["audit_id"]
        and digest(report) == entry["candidate"]["outcome_report_sha256"]
        and (study, patient) == (report["study_id"], report["patient_id"])
        and earliest
        <= instant(report["outcome_cutoff"])
        <= instant(report["reviewed_at"])
        <= instant(entry["recorded_at"])
        < instant(report["expires_at"]),
        "Persisted outcome report identity, chronology or digest",
    )
    for label, receipt in zip(("baseline", "candidate"), receipts, strict=True):
        require(
            report[f"{label}_receipt"] == receipt["id"]
            and report[f"{label}_receipt_digest"] == digest(receipt)
            and report[f"{label}_manifest"] == receipt["manifest_id"]
            and report[f"{label}_manifest_sha256"] == receipt["manifest_sha256"],
            "Outcome report bound manifest and receipt digests",
        )
    actual = []
    require((report["matched"], report["missing"]) == (4, 0), "Outcome coverage incomplete")
    for slot, horizon in zip(report["slots"], frozen["horizons_minutes"], strict=True):
        outcome = slot["outcome"]
        target = cutoff + timedelta(minutes=horizon)
        selected = observations[horizon // 5 - 1]
        expected = frozen["observations"][horizon // 5 - 1]["value_mg_dl"]
        require(
            slot["horizon_minutes"] == horizon
            and instant(slot["target_at"]) == target
            and math.isclose(
                slot["effective_lead_seconds"], (target - last_receipt).total_seconds()
            )
            and slot["reason"] is None
            and outcome["normalized_value"] == expected
            and outcome["original_unit"] == outcome["normalized_unit"] == "mg/dL"
            and outcome["revision_id"] == selected["revision"]
            and last_receipt
            < instant(outcome["measured_at"])
            == target
            <= instant(outcome["recorded_at"])
            <= instant(outcome["available_at"])
            <= instant(report["outcome_cutoff"]),
            "Exact outcome slot, value or lead",
        )
        actual.append(expected)
    points = {}
    recomputed = {}
    seed = frozen["initial_values_mg_dl"]
    slope = (seed[-1] - seed[0]) / (5 * (len(seed) - 1))
    age = (cutoff - instant(receipts[0]["measurement_anchor"])).total_seconds() / 60
    for label, receipt in zip(("baseline", "candidate"), receipts, strict=True):
        profile = receipt["profile"]
        predictions = [
            seed[-1] + (0 if label == "baseline" else slope * (h + age))
            for h in frozen["horizons_minutes"]
        ]
        radii = [r["radius"] for r in profiles[profile]["horizons"]]
        errors = [p - y for p, y in zip(predictions, actual, strict=True)]
        metrics = {
            "mae_mg_dl": mean(map(abs, errors)),
            "rmse_mg_dl": math.sqrt(mean(e * e for e in errors)),
            "bias_mg_dl": mean(errors),
            "interval_coverage": mean(abs(e) <= r for e, r in zip(errors, radii, strict=True)),
            "mean_interval_width_mg_dl": 2 * mean(radii),
        }
        for key, value in metrics.items():
            require(
                math.isclose(value, report[label][key], abs_tol=1e-10)
                and math.isclose(value, progress["recomputed_metrics"][label][key], abs_tol=1e-10),
                f"Independent metric mismatch for {label} {key}",
            )
        recomputed[label] = metrics
        points[label] = predictions
    require(
        report["status"] == "criteria_satisfied"
        and recomputed["candidate"]["mae_mg_dl"] < recomputed["baseline"]["mae_mg_dl"]
        and recomputed["candidate"]["interval_coverage"]
        >= frozen["qualification"]["minimum_coverage"],
        "Frozen engineering qualification criteria",
    )
    previous = instant(entry["recorded_at"])
    for revision, number, state in zip(
        progress["transitions"],
        (3, 4, 5, 6),
        ("approved", "active", "active", "rolled_back"),
        strict=True,
    ):
        row = revision["candidate"]
        now = instant(revision["recorded_at"])
        require(
            previous <= now < instant(report["expires_at"])
            and revision["revision"] == number
            and row["identity"] == lineage["candidateId"]
            and row["state"] == state
            and revision["actor_id"] == row["reviewer"] == actors["reviewer"]
            and row["outcome_evaluation"] == report
            and row["outcome_report_sha256"] == digest(report),
            "Journal ordering, qualified report linkage or independent reviewer",
        )
        previous = now
    approved, activated, monitored, rolled_back = [r["candidate"] for r in progress["transitions"]]
    [monitor] = monitored["monitors"]
    require(
        approved["monitors"] == activated["monitors"] == []
        and rolled_back["monitors"] == monitored["monitors"]
        and rolled_back["rollback_reason"] == "monitoring_concern"
        and instant(monitor["from_time"]) > instant(activated["candidate"]["through_time"])
        and monitor["metric_status"] == "observed_outcomes_unavailable",
        "Separate reproduction monitor and rollback invariants",
    )
    require(
        bool(terminal["consent_revocation"] and progress["research_report"]),
        "Withdrawal and report references",
    )
    return {
        "tested_commit": terminal["commit"],
        "tested_tree": terminal["tree"],
        "migration": terminal["migration"],
        "committed_observations": len(observations),
        "receipt_times": [r["received_at"] for r in receipts],
        "outcome_cutoff": report["outcome_cutoff"],
        "paired_metrics": recomputed,
        "predictions_mg_dl": points,
        "journal_revisions": [1, 2, 3, 4, 5, 6],
        "monitoring": "later-window-reproduction-only",
        "withdrawal": "terminal harness verified revoked database row and denied HTTP requests",
        "database_verification": "initial restored rows plus preserved terminal harness assertions",
        "manifest_limitations": [
            "No terminal database backup",
            "No terminal report and denial audit row export",
            "No independent monitoring outcome report",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.evidence, args.artifact), indent=2))


if __name__ == "__main__":
    main()
