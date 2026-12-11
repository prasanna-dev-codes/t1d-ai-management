"""Descriptive readiness factors for an approved-review workflow."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Literal
from uuid import UUID

from t1d_memory.episodes import foods_and_nutrients

from t1d_api.metabolic_inputs import MetabolicInputs

WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class ReadinessFactors:
    version: Literal["research-readiness-factors-v1"]
    state: Literal["criteria_pending"]
    capture_sha256: str
    window_start: datetime
    cutoff: datetime
    valid_cgm_instants: int
    conflicting_cgm_instants: int
    observed_span_seconds: float | None
    maximum_observation_gap_seconds: float | None
    confirmed_meals_with_nutrition: int
    legacy_reported_delivery_records: int
    legacy_activity_records: int
    evidence_revision_ids: tuple[UUID, ...]
    limitations: tuple[str, ...]


def assess_readiness(inputs: MetabolicInputs) -> ReadinessFactors:
    """Summarize a fresh committed view without deciding eligibility or training."""
    start = inputs.cutoff - WINDOW
    glucose: dict[datetime, list[tuple[Decimal, UUID]]] = {}
    meals = deliveries = activities = 0
    revisions: set[UUID] = set()
    for row in inputs.events:
        if (
            row.quality == "quarantined"
            or not start <= row.event_time <= inputs.cutoff
            or row.available_at > inputs.cutoff
        ):
            continue
        if row.kind == "cgm":
            value = row.data.get("glucose_mmol_l")
            if (
                row.data.get("sensor_status") == "valid"
                and isinstance(value, Decimal)
                and value.is_finite()
                and value > 0
            ):
                glucose.setdefault(row.event_time, []).append((value, row.id))
        elif row.kind == "meal" and foods_and_nutrients(row) is not None:
            meals += 1
            revisions.add(row.id)
        elif row.kind == "insulin" and row.data.get("event_kind") == "reported_delivery":
            deliveries += 1
            revisions.add(row.id)
        elif row.kind == "activity":
            activities += 1
            revisions.add(row.id)
    valid: list[datetime] = []
    conflicts = 0
    for time, readings in glucose.items():
        if len({value for value, _ in readings}) != 1:
            conflicts += 1
            continue
        valid.append(time)
        revisions.update(identity for _, identity in readings)
    valid.sort()
    observed_span = (valid[-1] - valid[0]).total_seconds() if len(valid) > 1 else None
    bounds = [start, *valid, inputs.cutoff]
    maximum_gap = (
        max((after - before).total_seconds() for before, after in pairwise(bounds))
        if valid
        else None
    )
    limitations = [
        "READINESS_CRITERIA_PENDING",
        "EXPANDED_DELIVERY_AND_CONTEXT_MAPPING_PENDING",
    ]
    if not valid:
        limitations.append("NO_USABLE_CGM")
    if conflicts:
        limitations.append("CONFLICTING_CGM_EXCLUDED")
    if not deliveries:
        limitations.append("LEGACY_REPORTED_DELIVERY_NOT_OBSERVED")
    if not activities:
        limitations.append("LEGACY_ACTIVITY_NOT_OBSERVED")
    return ReadinessFactors(
        version="research-readiness-factors-v1",
        state="criteria_pending",
        capture_sha256=inputs.digest(),
        window_start=start,
        cutoff=inputs.cutoff,
        valid_cgm_instants=len(valid),
        conflicting_cgm_instants=conflicts,
        observed_span_seconds=observed_span,
        maximum_observation_gap_seconds=maximum_gap,
        confirmed_meals_with_nutrition=meals,
        legacy_reported_delivery_records=deliveries,
        legacy_activity_records=activities,
        evidence_revision_ids=tuple(sorted(revisions)),
        limitations=tuple(limitations),
    )
