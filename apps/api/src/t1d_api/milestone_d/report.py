"""Audited, descriptive synthetic evidence summary."""

from datetime import timedelta
from uuid import UUID, uuid4

from t1d_memory.episodes import canonical_hash

from t1d_api.auth import Principal
from t1d_api.context_capture import capture_contextual_inputs
from t1d_api.data.service import audit
from t1d_api.db.session import Database, Scope
from t1d_api.feature_eligibility import assess_features
from t1d_api.memory_extension_store import verify_extensions
from t1d_api.memory_release import lock_memory_evidence
from t1d_api.memory_service import MemoryService, principal_check
from t1d_api.memory_snapshots import verify_sources
from t1d_api.milestone_d.contracts import (
    ResearchEvidenceReport,
    ResearchExtensionReference,
    ResearchProtocolEvidence,
)
from t1d_api.research_protocols import assess_protocols
from t1d_api.research_readiness import assess_readiness


def evidence_report(
    db: Database, scope: Scope, principal: Principal, correlation: UUID
) -> ResearchEvidenceReport:
    capture = capture_contextual_inputs(db, scope, principal, lookback=timedelta(days=7))
    events = capture.canonical.events
    extensions = tuple(
        row.reference
        for row in (*capture.actual_delivery, *capture.insulin_intent, *capture.context)
    )
    event_ids = [event.id for event in events]
    selected = next(
        (
            event.id
            for event in reversed(events)
            if event.kind == "meal"
            and event.quality != "quarantined"
            and event.data.get("status") == "confirmed"
        ),
        None,
    )
    protocols = assess_protocols(capture, confirmed_meal_revision=selected)
    cutoff = capture.canonical.cutoff
    readiness = assess_readiness(capture.canonical)
    measurements = next((rows for identity, rows in capture.weighing if identity == selected), ())
    delivery = [entry.reference for entry in capture.actual_delivery]
    features = assess_features(capture)
    capture_digest = features.capture_sha256
    feature_digest = canonical_hash(features.model_dump(mode="json"))
    result = ResearchEvidenceReport(
        id=uuid4(),
        from_time=capture.window_start,
        through_time=cutoff,
        observed_cgm_count=readiness.valid_cgm_instants,
        confirmed_meal_count=sum(
            event.kind == "meal"
            and event.quality != "quarantined"
            and event.data.get("status") == "confirmed"
            for event in events
        ),
        weighed_meal_count=len(capture.weighing),
        actual_delivery_count=len(capture.actual_delivery),
        insulin_intent_count=len(capture.insulin_intent),
        context_count=len(capture.context),
        canonical_sha256=capture_digest,
        evidence_revision_ids=sorted([*event_ids, *(ref.revision_id for ref in extensions)]),
        extension_evidence=[
            ResearchExtensionReference.model_validate(ref, from_attributes=True)
            for ref in sorted(extensions, key=lambda entry: (entry.kind, entry.revision_id))
        ],
        protocol_unavailable={entry.protocol: list(entry.reason_codes) for entry in protocols},
        protocol_evidence=[
            ResearchProtocolEvidence(
                protocol=entry.protocol,
                capture_sha256=capture_digest,
                audit_correlation_id=correlation,
                feature_evidence_sha256=feature_digest,
                meal_revision=entry.meal_revision,
                food_revisions=sorted({row.food_revision for row in measurements})
                if entry.meal_revision
                else [],
                nutrient_revisions=sorted({row.reference_revision for row in measurements})
                if entry.meal_revision
                else [],
                cgm_revisions=list(entry.glucose_revisions),
                delivery_revisions=[ref.revision_id for ref in delivery],
                product_revisions=sorted(
                    {ref.product_revision for ref in delivery if ref.product_revision is not None}
                ),
                reason_codes=list(entry.reason_codes),
            )
            for entry in protocols
        ],
        feature_eligibility=features,
        personalization_readiness=readiness.state,
        limitations=sorted({*capture.limitations, *readiness.limitations}),
    )
    with db.sessions.begin() as session:
        MemoryService.authorize_synthetic(session, scope)
        lock_memory_evidence(session, scope, event_ids, extensions, fresh=True)
        verify_sources(session, scope, event_ids, fresh=True)
        if extensions:
            verify_extensions(session, scope, cutoff, extensions, fresh=True)
        principal_check(scope, principal)
        audit(session, scope, "research_evidence_report", "research_report", result.id, correlation)
    return result
