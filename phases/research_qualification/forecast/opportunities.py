"""Offline opportunity-denominator sensitivity analysis for synthetic shadow dry runs."""

from collections import Counter, defaultdict
from datetime import timedelta
from statistics import mean
from uuid import UUID

from t1d_forecasting.contracts import HORIZONS
from t1d_forecasting.prospective import (
    AttemptLog,
    Observations,
    Protocol,
    Readings,
    ReceiptLog,
    check_attempt,
    evaluate,
)


def audit_opportunities(
    protocol: Protocol,
    protocol_sha256: str,
    attempts: AttemptLog,
    receipts: ReceiptLog,
    observations: Observations,
    *,
    withdrawn: frozenset[UUID] = frozenset(),
) -> dict:
    """Compare sensed excursion difficulty for issued and unissued scheduled opportunities.

    The denominator is the sealed schedule. A custodian must remove all withdrawn
    participant evidence before analysis, including historical evidence. A withdrawal
    removes the whole participant from this deliberately conservative synthetic analysis.
    """
    if protocol.evidence_kind != "synthetic":
        raise ValueError("Only synthetic qualification is enabled")
    people = {entry.participant for entry in protocol.enrollments}
    if not withdrawn <= people:
        raise ValueError("Unknown withdrawal")
    for entries in (attempts.forecasts, receipts.receipts, observations.readings):
        if any(row.participant in withdrawn for row in entries):
            raise ValueError("Withdrawn participant evidence must be removed by the custodian")
    # Reuse the authoritative schedule, source/revision, duplicate and receipt checks.
    primary = evaluate(protocol, protocol_sha256, attempts, receipts, observations)
    groups = {group.name: group for group in protocol.groups}
    scopes = {e.participant: groups[e.group] for e in protocol.enrollments}
    sensor = Readings(observations, scopes)
    forecast = {(row.participant, row.anchor): row for row in attempts.forecasts}
    receipt = {(row.participant, row.anchor): row for row in receipts.receipts}
    output = {}
    for group_name, group in groups.items():
        scheduled = excluded = issued = 0
        difficulty = defaultdict(lambda: defaultdict(list))
        counts = Counter()
        for entry in protocol.enrollments:
            if entry.group != group_name:
                continue
            if entry.participant in withdrawn:
                excluded += entry.attempts
                continue
            scheduled += entry.attempts
            for index in range(entry.attempts):
                anchor = entry.start + timedelta(minutes=index * entry.stride_minutes)
                key = entry.participant, anchor
                attempt, logged = forecast.get(key), receipt.get(key)
                reason = check_attempt(protocol, group, attempt, logged)
                if not reason and sensor.anchor(attempt, group) is None:
                    reason = "invalid-or-unavailable-input"
                status = "unissued" if reason else "issued"
                if not reason:
                    issued += 1
                counts[reason or "issued"] += 1
                # Same reference timestamp for both strata, independent of when
                # the model runs. This is an excursion diagnostic, not a dose label.
                cutoff = anchor + timedelta(seconds=group.max_issue_delay_seconds)
                ref = sensor.at(entry.participant, anchor, cutoff)
                latest = ref.observed_mg_dl() if ref else None
                for horizon in HORIZONS:
                    outcome = sensor.at(
                        entry.participant, anchor + timedelta(minutes=horizon), protocol.review_at
                    )
                    value = outcome.observed_mg_dl() if outcome else None
                    if latest is not None and value is not None:
                        difficulty[status, horizon][entry.participant].append(abs(value - latest))
        summary = {}
        for status in ("issued", "unissued"):
            summary[status] = {}
            for h in HORIZONS:
                by_patient = difficulty[status, h]
                total = sum(map(len, by_patient.values()))
                summary[status][str(h)] = {
                    "matched": total,
                    "participants_with_matches": len(by_patient),
                    "unmatched": (issued if status == "issued" else scheduled - issued) - total,
                    "participant_balanced_persistence_mae": mean(map(mean, by_patient.values()))
                    if total
                    else None,
                }
        output[group_name] = {
            "scheduled_nonwithdrawn": scheduled,
            "withdrawn_scheduled": excluded,
            "issued": issued,
            "unissued": scheduled - issued,
            "statuses": dict(counts),
            "excursion_by_status": summary,
        }
    return {
        "format": "synthetic-opportunity-sensitivity-v1",
        "groups": output,
        "primary_engineering_gates_met": primary["aggregate_engineering_gates_met"],
        "clinical_use_authorized": False,
    }
