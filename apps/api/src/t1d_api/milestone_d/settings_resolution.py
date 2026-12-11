"""Adapt Archit's latest-known/effective selection to the committed profile ledger."""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from t1d_api.db.session import Scope

from .contracts import ProfileInput, SettingResolution, StoredRevision
from .store import list_rows


def lock_records(session: Session, scope: Scope, group: str) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": f"milestone-d:{scope.study_id}:{scope.patient_id}:{group}"},
    )


def resolve_setting(
    session: Session,
    scope: Scope,
    name: str,
    effective_at: datetime,
    historical_cutoff: datetime | None,
) -> SettingResolution:
    # The ledger has no historical transaction-visibility index or pinned profile snapshot.
    # Its server timestamps precede commit and cannot establish membership at that cutoff.
    if historical_cutoff is not None:
        return SettingResolution(status="unavailable", reason="unverified_historical_visibility")

    # Profile writes take the same transaction lock. At READ COMMITTED the following SELECT
    # sees one committed view after any preceding writer and holds off new writes until audit.
    lock_records(session, scope, "profile")
    rows = list_rows(session, "patient_extensions", scope, "profile")
    if len(rows) > 200:
        return SettingResolution(status="unavailable", reason="history_limit")
    latest: dict[str, StoredRevision] = {}
    for row in rows:
        previous = latest.get(row.identity)
        if previous is None or row.revision > previous.revision:
            latest[row.identity] = row
    candidates = []
    for row in latest.values():
        profile = ProfileInput.model_validate(row.payload)
        if not (
            profile.effective_from <= effective_at
            and (profile.effective_until is None or effective_at < profile.effective_until)
        ):
            continue
        for value in profile.settings:
            if value.name == name:
                candidates.append((row, profile, value))
    if not candidates:
        return SettingResolution(status="unavailable", reason="missing")
    if len(candidates) != 1:
        return SettingResolution(status="unavailable", reason="overlap")
    row, profile, value = candidates[0]
    if profile.status == "revoked":
        return SettingResolution(status="unavailable", reason="revoked")
    if profile.status != "approved":
        return SettingResolution(status="unavailable", reason="pending_review")
    return SettingResolution(
        status="available",
        reason=None,
        revision_id=row.id,
        value=value.value,
        unit=value.unit,
        effective_from=profile.effective_from,
        effective_until=profile.effective_until,
        reviewer_id=row.actor_id,
        approval_evidence=profile.evidence,
        ledger_recorded_at=row.recorded_at,
    )
