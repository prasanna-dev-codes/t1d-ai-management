"""Internal context capture from one committed synthetic research view."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import select

from t1d_api.auth import Principal
from t1d_api.data.schemas import WeighingEvidence
from t1d_api.db.models import EventRevision
from t1d_api.db.session import Database, Scope
from t1d_api.memory_extension_evidence import ExtensionEvidence, select_historical_extensions
from t1d_api.memory_extension_store import read_extensions
from t1d_api.memory_service import MemoryService, principal_check
from t1d_api.memory_snapshots import committed_cutoff
from t1d_api.memory_store import canonical_events
from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.milestone_d.contracts import SettingResolution
from t1d_api.milestone_d.settings_resolution import resolve_setting


@dataclass(frozen=True)
class ContextualMetabolicInputs:
    version: Literal["contextual-metabolic-inputs-v1"]
    canonical: MetabolicInputs
    window_start: datetime
    actual_delivery: tuple[ExtensionEvidence, ...]
    insulin_intent: tuple[ExtensionEvidence, ...]
    context: tuple[ExtensionEvidence, ...]
    settings: tuple[tuple[str, SettingResolution], ...]
    weighing: tuple[tuple[UUID, tuple[WeighingEvidence, ...]], ...]
    limitations: tuple[str, ...]


def capture_contextual_inputs(
    database: Database,
    scope: Scope,
    principal: Principal,
    *,
    lookback: timedelta,
    settings: Sequence[str] = (),
    historical_cutoff: datetime | None = None,
) -> ContextualMetabolicInputs:
    """Read exact eligible revisions; consumers must authorize any subsequent release."""
    if not timedelta(0) < lookback <= timedelta(days=7) or len(settings) > 20:
        raise ValueError("Unsupported bounded context request")
    if historical_cutoff is not None:
        raise ValueError("unverified_historical_visibility")
    principal_check(scope, principal)
    with database.sessions.begin() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        cutoff = committed_cutoff(session)
        MemoryService.authorize_synthetic(session, scope)
        window_start = cutoff - lookback
        events = canonical_events(session, scope, cutoff, include_quarantined=True)
        eligible = tuple(event for event in events if window_start <= event.event_time <= cutoff)
        meals = [
            event.id
            for event in eligible
            if event.kind == "meal"
            and event.quality != "quarantined"
            and event.data.get("status") == "confirmed"
        ]
        measurement_rows = session.execute(
            select(EventRevision.id, EventRevision.provenance)
            .where(
                EventRevision.study_id == scope.study_id,
                EventRevision.patient_id == scope.patient_id,
                EventRevision.id.in_(meals),
            )
            .order_by(EventRevision.id)
        )
        weighing_adapter = TypeAdapter(tuple[WeighingEvidence, ...])
        weighing = tuple(
            (identity, weighing_adapter.validate_python(provenance["weighing_evidence"]))
            for identity, provenance in measurement_rows
            if provenance.get("weighing_evidence") is not None
        )
        rows, sources, products = read_extensions(session, scope, cutoff)
        evidence = select_historical_extensions(
            rows,
            scope,
            window_start=window_start,
            window_end=cutoff,
            cutoff=cutoff,
            approved_sources=sources,
            approved_products=products,
        )
        profiles = tuple(
            (key, resolve_setting(session, scope, key, cutoff, None))
            for key in sorted(set(settings))
        )
    actual = tuple(item for item in evidence if item.reference.classification == "delivered")
    intent = tuple(item for item in evidence if item.reference.classification == "insulin_intent")
    context = tuple(item for item in evidence if item.reference.classification == "patient_context")
    limitations = []
    if not actual:
        limitations.append("ACTUAL_DELIVERY_HISTORY_UNAVAILABLE")
    if not context:
        limitations.append("CONTEXT_HISTORY_UNAVAILABLE")
    return ContextualMetabolicInputs(
        version="contextual-metabolic-inputs-v1",
        canonical=MetabolicInputs(cutoff, eligible),
        window_start=window_start,
        actual_delivery=actual,
        insulin_intent=intent,
        context=context,
        settings=profiles,
        weighing=weighing,
        limitations=tuple(limitations),
    )
