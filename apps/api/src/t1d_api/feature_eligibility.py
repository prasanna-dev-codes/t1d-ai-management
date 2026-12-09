"""Describe latest-known research features from an already committed, scoped capture."""

from collections import Counter
from datetime import datetime
from decimal import Decimal
from typing import Literal

from t1d_memory.contracts import Event
from t1d_memory.episodes import foods_and_nutrients

from t1d_api.context_capture import ContextualMetabolicInputs
from t1d_api.memory_extension_evidence import ExtensionEvidence
from t1d_api.milestone_d.contracts import (
    CanonicalEligibility,
    CanonicalFeatureEvidence,
    ContextInput,
    DeliveryInput,
)
from t1d_api.synthetic_forecast.canonical import canonical_forecast_features, canonical_reading
from t1d_api.synthetic_forecast.engine import Abstain

NUTRIENTS = (
    ("carbohydrate_g", "g"),
    ("protein_g", "g"),
    ("fat_g", "g"),
    ("energy_kcal", "kcal"),
)


def _canonical(event: Event, feature: str) -> CanonicalFeatureEvidence:
    binding = event.data.get("source_binding")
    ref = binding.get("source_ref") if isinstance(binding, dict) else None
    version = binding.get("source_version") if isinstance(binding, dict) else None
    recorded = event.data.get("recorded_at")
    return CanonicalFeatureEvidence(
        feature=feature,
        revision_id=event.id,
        source_ref=ref if isinstance(ref, str) else None,
        source_version=version if isinstance(version, str) else None,
        event_at=event.event_time,
        source_recorded_at=recorded if isinstance(recorded, datetime) else None,
        available_at=event.available_at,
        quality=event.quality,
        status="quarantined" if event.quality == "quarantined" else "unavailable",
        reason="CANONICAL_QUARANTINE" if event.quality == "quarantined" else None,
    )


def _value(
    row: CanonicalFeatureEvidence,
    value: Decimal | int | float | str | None,
    unit: str | None,
    *,
    method: str | None = None,
    reason: str = "VALUE_NOT_RECORDED",
) -> CanonicalFeatureEvidence:
    return row.model_copy(
        update={
            "value": str(value) if value is not None else None,
            "original_unit": unit,
            "normalized_unit": unit,
            "method": method,
            "status": "eligible" if value is not None else "missing",
            "reason": None if value is not None else reason,
        }
    )


def _glucose(event: Event, count: int) -> CanonicalFeatureEvidence:
    row = _canonical(event, "cgm.observation")
    if row.status == "quarantined":
        return row
    try:
        reading = canonical_reading(event)
    except Abstain:
        return row.model_copy(update={"status": "unsupported", "reason": "INVALID_CGM_FIELDS"})
    row = row.model_copy(update={"original_unit": reading.unit, "normalized_unit": "mmol/L"})
    if count > 1:
        return row.model_copy(update={"reason": "CONFLICTING_CGM_AT_EVENT_TIME"})
    if reading.value is None:
        return row.model_copy(update={"status": "missing", "reason": "CGM_VALUE_MISSING"})
    value = event.data.get("glucose_mmol_l")
    method = event.data.get("conversion_version")
    if (
        not reading.valid_sensor
        or not isinstance(value, Decimal)
        or not value.is_finite()
        or value <= 0
        or not isinstance(method, str)
        or set(reading.quality_flags)
        - {"SOURCE_RECORDED_AFTER_EVENT", "INGESTED_AFTER_SOURCE_RECORDING"}
    ):
        return row.model_copy(update={"reason": "CGM_VALIDITY_OR_CONVERSION_UNAVAILABLE"})
    return row.model_copy(update={"value": str(value), "method": method, "status": "eligible"})


def _meal(capture: ContextualMetabolicInputs, event: Event) -> list[CanonicalFeatureEvidence]:
    root = _canonical(event, "meal.confirmed")
    if root.status == "quarantined":
        return [root]
    if event.data.get("status") != "confirmed":
        return [root.model_copy(update={"reason": "MEAL_UNCONFIRMED"})]
    root = root.model_copy(update={"status": "eligible"})
    items = [root]
    evidence = next(
        (observations for identity, observations in capture.weighing if identity == event.id), ()
    )
    for observation in evidence:
        port = root.model_copy(
            update={
                "feature": f"meal.measured_portion.{observation.component_index}",
                "event_at": observation.measured_at,
                "dependencies": [observation.food_revision, observation.reference_revision],
            }
        )
        items.append(_value(port, observation.grams, "g", method="weighed-provenance-v1"))
    if not evidence:
        items.append(
            _value(
                root.model_copy(update={"feature": "meal.measured_portion"}),
                None,
                "g",
                reason="WEIGHING_PROVENANCE_ABSENT",
            )
        )
    items.append(
        root.model_copy(
            update={
                "feature": "meal.estimated_portion",
                "status": "unsupported",
                "reason": "PORTION_PROPOSALS_ARE_NOT_CANONICAL_OBSERVATIONS",
            }
        )
    )
    nutrition = foods_and_nutrients(event)
    totals = event.data.get("nutrition_records")
    aggregate = (
        next(
            (
                entry
                for entry in totals
                if isinstance(entry, dict) and entry.get("scope") == "meal_total"
            ),
            None,
        )
        if isinstance(totals, list)
        else None
    )
    for name, unit in NUTRIENTS:
        row = root.model_copy(
            update={
                "feature": f"meal.{name}",
                "dependencies": sorted({obs.reference_revision for obs in evidence}),
                "uncertainty": "reported"
                if aggregate and aggregate.get("uncertainty")
                else "unqualified",
            }
        )
        method = aggregate.get("method_version") if aggregate else None
        amount = getattr(nutrition[1], name) if nutrition is not None else None
        items.append(
            _value(
                row,
                amount,
                unit,
                method=method if isinstance(method, str) else None,
                reason="REVIEWED_NUTRIENT_TOTAL_ABSENT",
            )
        )
    return items


def _typed(evidence: ExtensionEvidence) -> list[CanonicalFeatureEvidence]:
    payload, ref = evidence.payload, evidence.reference
    root = CanonicalFeatureEvidence(
        feature=ref.classification,
        revision_id=ref.revision_id,
        source_ref=ref.source_ref,
        source_version=ref.source_version,
        ledger_recorded_at=evidence.ledger_recorded_at,
        quality=evidence.quality,
        status="eligible",
        dependencies=[ref.product_revision] if ref.product_revision is not None else [],
    )
    if isinstance(payload, DeliveryInput):
        fact = root.model_copy(
            update={
                "feature": f"{ref.classification}.{payload.event_kind}",
                "event_at": payload.event_time,
                "end_at": payload.end_at,
            }
        )
        if payload.event_kind == "cancelled":
            return [
                fact.model_copy(
                    update={
                        "status": "not_applicable",
                        "reason": "CANCELLED_INTENT_HAS_NO_AMOUNT",
                        "dependencies": [*fact.dependencies, payload.plan_revision]
                        if payload.plan_revision
                        else fact.dependencies,
                    }
                )
            ]
        return [_value(fact, payload.quantity, payload.unit, reason="DELIVERY_AMOUNT_UNKNOWN")]
    assert isinstance(payload, ContextInput)
    fact = root.model_copy(
        update={
            "feature": f"context.{payload.context_kind}",
            "event_at": payload.started_at,
            "end_at": payload.ended_at,
            "source_recorded_at": payload.source_recorded_at,
        }
    )
    if payload.completion == "partial":
        return [
            fact.model_copy(
                update={
                    "status": "unavailable",
                    "reason": "PARTIAL_INTERVAL",
                    "original_unit": payload.unit_or_scale,
                }
            )
        ]
    measured = _value(fact, payload.value, payload.unit_or_scale)
    if payload.ended_at is None or payload.context_kind not in {"activity", "sleep"}:
        return [measured]
    duration = (payload.ended_at - payload.started_at).total_seconds()
    duration_feature = _value(
        fact.model_copy(update={"feature": f"context.{payload.context_kind}.duration"}),
        duration,
        "s",
        method="elapsed-complete-interval-v1",
    )
    return [measured, duration_feature]


def assess_features(capture: ContextualMetabolicInputs) -> CanonicalEligibility:
    events = capture.canonical.events
    counts = Counter(event.event_time for event in events if event.kind == "cgm")
    features = []
    for event in events:
        if event.kind == "cgm":
            features.append(_glucose(event, counts[event.event_time]))
        elif event.kind == "meal":
            features.extend(_meal(capture, event))
        elif event.kind in {"insulin", "activity"}:
            row = _canonical(event, f"legacy.{event.kind}")
            features.append(
                row.model_copy(
                    update={
                        "status": "unsupported" if row.status != "quarantined" else "quarantined",
                        "reason": "LEGACY_RECORD_NOT_TYPED_CONTEXT_OR_PRODUCT_BOUND"
                        if row.status != "quarantined"
                        else row.reason,
                    }
                )
            )
    for evidence in (*capture.actual_delivery, *capture.insulin_intent, *capture.context):
        features.extend(_typed(evidence))
    try:
        glucose = canonical_forecast_features(capture.canonical)
    except Abstain as failure:
        features.append(
            CanonicalFeatureEvidence(
                feature="cgm.research_grid", status="unavailable", reason=str(failure)
            )
        )
    else:
        revisions = [row.id for row in glucose.readings]
        for name, value, unit in (
            ("cadence", 300, "s"),
            (
                "freshness",
                (capture.canonical.cutoff - glucose.readings[-1].event_time).total_seconds(),
                "s",
            ),
            ("continuity", len(revisions), "readings"),
            ("trend", glucose.features[3] * 10, "mg/dL/min"),
        ):
            root = CanonicalFeatureEvidence(
                feature=f"cgm.{name}", status="eligible", dependencies=revisions
            )
            features.append(_value(root, value, unit, method="cgm12-five-minute-age-aware-v1"))
    for name, setting in capture.settings:
        status: Literal["eligible", "unavailable"] = (
            "eligible" if setting.status == "available" else "unavailable"
        )
        features.append(
            CanonicalFeatureEvidence(
                feature=f"setting.{name}",
                revision_id=setting.revision_id,
                event_at=setting.effective_from,
                end_at=setting.effective_until,
                ledger_recorded_at=setting.ledger_recorded_at,
                reviewer_id=setting.reviewer_id,
                approval_evidence=setting.approval_evidence,
                value=str(setting.value) if setting.value is not None else None,
                original_unit=setting.unit,
                normalized_unit=setting.unit,
                status=status,
                reason=setting.reason,
                method="committed-profile-resolution-v1",
            )
        )
    if not capture.settings:
        features.append(
            CanonicalFeatureEvidence(
                feature="setting",
                status="unavailable",
                reason="NO_APPROVED_PROTOCOL_SETTING_REQUIREMENTS",
            )
        )
    return CanonicalEligibility(
        capture_sha256=capture.canonical.digest(),
        committed_view_at=capture.canonical.cutoff,
        items=features,
    )
