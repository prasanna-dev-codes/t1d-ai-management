"""Memory-specific eligibility over a scoped, committed extension read."""

from collections.abc import Iterable, Set
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from t1d_api.db.session import Scope
from t1d_api.milestone_d.contracts import ContextInput, DeliveryInput, StoredRevision

SourceVersion = tuple[str, str]


@dataclass(frozen=True)
class ExtensionRevision:
    """The canonical reader supplies source and quality facts; absent facts stay absent."""

    study_id: UUID
    patient_id: UUID
    record: StoredRevision
    source: SourceVersion | None
    quality: Literal["accepted", "warning", "quarantined"] | None


@dataclass(frozen=True)
class ExtensionReference:
    kind: Literal["delivery", "context"]
    revision_id: UUID
    revision: int
    source_ref: str
    source_version: str
    product_revision: UUID | None
    classification: Literal["delivered", "insulin_intent", "patient_context"]


@dataclass(frozen=True)
class ExtensionEvidence:
    reference: ExtensionReference
    quality: Literal["accepted", "warning"]
    payload: DeliveryInput | ContextInput
    ledger_recorded_at: datetime | None = None


def resolve_extension(
    revision: ExtensionRevision,
    scope: Scope,
    approved_sources: Set[SourceVersion],
    approved_products: Set[UUID],
) -> ExtensionEvidence | None:
    """Resolve an exact revision with current approvals, without consulting its successor."""
    quality = revision.quality
    if (
        (revision.study_id, revision.patient_id) != (scope.study_id, scope.patient_id)
        or revision.source is None
        or revision.source not in approved_sources
        or (quality != "accepted" and quality != "warning")
    ):
        return None
    row = revision.record
    source_ref, version = revision.source
    if not source_ref or not version or row.payload.get("source") != source_ref:
        return None
    payload: DeliveryInput | ContextInput
    classification: Literal["delivered", "insulin_intent", "patient_context"]
    kind: Literal["delivery", "context"]
    product = None
    if row.kind == "delivery":
        kind = "delivery"
        payload = DeliveryInput.model_validate(row.payload)
        product = payload.product_revision
        if product not in approved_products:
            return None
        classification = (
            "delivered"
            if payload.event_kind in {"reported_actual", "observed", "delivered_basal"}
            else "insulin_intent"
        )
    elif row.kind == "context":
        kind = "context"
        payload = ContextInput.model_validate(row.payload)
        classification = "patient_context"
    else:
        return None
    if payload.identity != row.identity or payload.predecessor != row.supersedes_id:
        raise ValueError("Conflicting extension provenance")
    reference = ExtensionReference(
        kind, row.id, row.revision, source_ref, version, product, classification
    )
    return ExtensionEvidence(
        reference,
        quality,
        payload,
        row.recorded_at,
    )


def select_historical_extensions(
    committed: Iterable[ExtensionRevision],
    scope: Scope,
    *,
    window_start: datetime,
    window_end: datetime,
    cutoff: datetime,
    approved_sources: Set[SourceVersion],
    approved_products: Set[UUID],
) -> tuple[ExtensionEvidence, ...]:
    """Use rows from the already established committed view, never inferred visibility."""
    if (
        any(value.utcoffset() is None for value in (window_start, window_end, cutoff))
        or not window_start <= window_end <= cutoff
    ):
        raise ValueError("Invalid historical extension window")
    latest: dict[tuple[str, str], ExtensionRevision] = {}
    for revision in committed:
        row = revision.record
        if (
            (revision.study_id, revision.patient_id) != (scope.study_id, scope.patient_id)
            or row.recorded_at > cutoff
            or row.kind not in {"delivery", "context"}
        ):
            continue
        key = row.kind, row.identity
        previous = latest.get(key)
        if previous is not None and previous.record.revision == row.revision:
            if previous != revision:
                raise ValueError("Conflicting extension revision")
        elif previous is None or row.revision > previous.record.revision:
            latest[key] = revision

    result = []
    for revision in latest.values():
        evidence = resolve_extension(revision, scope, approved_sources, approved_products)
        if evidence is None:
            continue
        payload = evidence.payload
        if isinstance(payload, DeliveryInput):
            start = payload.event_time
            recorded = None
        else:
            start = payload.started_at
            recorded = payload.source_recorded_at
        end = payload.ended_at if isinstance(payload, ContextInput) else payload.end_at
        in_window = window_start <= (end or start) <= window_end
        if in_window and (recorded is None or recorded <= cutoff):
            result.append(evidence)
    return tuple(sorted(result, key=lambda e: (e.reference.kind, e.reference.revision_id.int)))
