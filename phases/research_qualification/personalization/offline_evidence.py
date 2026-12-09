"""Verify a separately delivered offline evidence envelope. No journal permissions."""

import hashlib
import json
import math
import re
from typing import Any


def digest(report: dict[str, Any]) -> str:
    payload = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def assess(envelope: dict[str, Any], artifact_digest: str, report_digest: str) -> str:
    """Callers supply externally pinned artifact and evaluation report identities."""
    report = envelope.get("report")
    if not isinstance(report, dict):
        return "missing_evidence"
    try:
        actual_digest = digest(report)
    except (TypeError, ValueError):
        return "report_integrity_failure"
    if not re.fullmatch(r"[0-9a-f]{64}", report_digest) or actual_digest != report_digest:
        return "report_integrity_failure"
    if (
        not re.fullmatch(r"[0-9a-f]{64}", artifact_digest)
        or report.get("artifact_sha256") != artifact_digest
    ):
        return "artifact_mismatch"
    if report.get("protocol") != "synthetic-paired-mae-v1":
        return "unsupported_protocol"
    if (
        type(report.get("matched")) is not int
        or report["matched"] <= 0
        or type(report.get("eligible")) is not int
        or report["matched"] != report["eligible"]
    ):
        return "incomplete_outcomes"
    candidate, baseline = report.get("candidate_mae"), report.get("baseline_mae")
    if not all(
        type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in (candidate, baseline)
    ):
        return "invalid_metric"
    if candidate > baseline:
        return "candidate_underperforms"
    if candidate == baseline:
        return "research_criterion_failed"
    return "research_criterion_passed"
