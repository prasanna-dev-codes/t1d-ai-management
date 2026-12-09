"""Offline timing verification for a currently authorized synthetic V2 evidence export."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from t1d_api.synthetic_forecast.input_manifest import reproduce_forecast
from t1d_api.synthetic_forecast.persistence import ForecastEvidenceExport
from t1d_memory.episodes import canonical_hash


@dataclass(frozen=True)
class Receipt:
    """Pinned separately by the evaluator at post-commit receipt, never inferred from the export."""

    study: UUID
    patient: UUID
    opportunity: datetime
    received: datetime
    export_sha256: str


def effective_leads(
    export: ForecastEvidenceExport, receipt: Receipt, review_time: datetime
) -> dict[int, float]:
    """Return remaining minutes at independent receipt. No outcome or authorization decision."""
    if any(
        t.utcoffset() is None
        for t in (receipt.opportunity, receipt.received, export.issued_at, review_time)
    ):
        raise ValueError("Explicit time offsets required")
    stored = export.forecast
    m = stored.inputs
    if canonical_hash(export.model_dump(mode="json")) != receipt.export_sha256:
        raise ValueError("Export differs from the independent receipt")
    if (m.study_id, m.patient_id) != (receipt.study, receipt.patient):
        raise ValueError("Wrong receipt scope")
    if (
        not receipt.opportunity
        <= m.cutoff
        <= export.issued_at
        <= receipt.received
        <= review_time
        < m.expires_at
    ):
        raise ValueError("Capture, receipt or review outside the valid window")
    if (
        export.capture_audit_id == export.export_audit_id
        or stored.digest() != export.stored_manifest_sha256
    ):
        raise ValueError("Inconsistent audit or manifest identity")
    ids = [s.revision_id for s in stored.sources]
    if (
        len(set(ids)) != len(ids)
        or set(ids) != {r.id for r in m.readings}
        or any(
            (s.study_id, s.patient_id) != (receipt.study, receipt.patient)
            or not s.source_version
            or not s.source_ref
            for s in stored.sources
        )
    ):
        raise ValueError("Invalid pinned source membership")
    if tuple(reproduce_forecast(m, m.digest())) != export.points:
        raise ValueError("Result differs from pinned artifact")
    return {
        p.horizon_minutes: (p.target_time - receipt.received).total_seconds() / 60
        for p in export.points
    }
