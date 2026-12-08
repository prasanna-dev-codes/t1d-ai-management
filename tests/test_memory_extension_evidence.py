from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from t1d_api.db.session import Scope
from t1d_api.memory_extension_evidence import (
    ExtensionEvidence,
    ExtensionRevision,
    resolve_extension,
    select_historical_extensions,
)
from t1d_api.milestone_d.contracts import ContextInput, DeliveryInput, StoredRevision

SCOPE = Scope(UUID(int=1), UUID(int=2), UUID(int=3))
WHEN = datetime(2026, 1, 1, tzinfo=UTC)
END = WHEN + timedelta(hours=2)
CUTOFF = END + timedelta(days=1)
PRODUCT = UUID(int=4)
SOURCE = ("synthetic:eligibility-fixture", "1")


def candidate(kind: str, event_kind: str | None = None) -> ExtensionRevision:
    payload: dict[str, str | None] = {"identity": kind, "source": SOURCE[0]}
    if kind == "delivery":
        payload.update(
            event_kind=event_kind,
            product_revision=str(PRODUCT),
            event_time=WHEN.isoformat(),
            missing_reason="unknown",
        )
        if event_kind in {"delivered_basal", "programmed_basal"}:
            payload.update(end_at=END.isoformat(), quantity="1.0", unit="U/hour")
            payload["missing_reason"] = None
        if event_kind == "cancelled":
            payload["plan_revision"] = str(UUID(int=5))
    else:
        payload.update(
            context_kind="sleep",
            started_at=WHEN.isoformat(),
            completion="partial",
            missing_reason="not_reported",
        )
    row = StoredRevision.model_validate(
        {
            "id": uuid4(),
            "kind": kind,
            "identity": kind,
            "revision": 1,
            "supersedes_id": None,
            "actor_id": SCOPE.actor_id,
            "recorded_at": END,
            "payload": payload,
        }
    )
    return ExtensionRevision(SCOPE.study_id, SCOPE.patient_id, row, SOURCE, "accepted")


def select(*rows: ExtensionRevision) -> tuple[ExtensionEvidence, ...]:
    return select_historical_extensions(
        rows,
        SCOPE,
        window_start=WHEN,
        window_end=END,
        cutoff=CUTOFF,
        approved_sources={SOURCE},
        approved_products={PRODUCT},
    )


@pytest.mark.parametrize(
    "kind, expected",
    [
        ("reported_actual", "delivered"),
        ("observed", "delivered"),
        ("delivered_basal", "delivered"),
        ("planned", "insulin_intent"),
        ("programmed_basal", "insulin_intent"),
        ("cancelled", "insulin_intent"),
    ],
)
def test_delivery_classification_preserves_status_and_units(kind: str, expected: str) -> None:
    revision = candidate("delivery", kind)
    [evidence] = select(revision)
    assert evidence.reference.classification == expected
    assert evidence.reference.revision_id == revision.record.id
    assert (evidence.reference.source_ref, evidence.reference.source_version) == SOURCE
    assert evidence.reference.product_revision == PRODUCT
    payload = evidence.payload
    assert isinstance(payload, DeliveryInput) and payload.event_kind == kind
    if kind in {"delivered_basal", "programmed_basal"}:
        assert payload.unit == "U/hour" and payload.end_at == END
    else:
        assert payload.quantity is None and payload.missing_reason == "unknown"


def test_partial_context_and_exact_replay_preserve_missingness() -> None:
    old = candidate("context")
    newer = replace(old, record=old.record.model_copy(update={"id": uuid4(), "revision": 2}))
    [selected] = select(newer, old)
    assert selected.reference.revision_id == newer.record.id
    older_replay = resolve_extension(old, SCOPE, {SOURCE}, {PRODUCT})
    assert older_replay is not None
    payload = older_replay.payload
    assert isinstance(payload, ContextInput) and payload.context_kind == "sleep"
    assert payload.completion == "partial" and payload.ended_at is None
    assert payload.value is None and payload.missing_reason == "not_reported"
    assert resolve_extension(old, SCOPE, {(SOURCE[0], "2")}, {PRODUCT}) is None


def test_latest_ineligible_extension_suppresses_predecessor() -> None:
    old = candidate("delivery", "reported_actual")
    newer = replace(old, record=old.record.model_copy(update={"id": uuid4(), "revision": 2}))
    assert select(old, replace(newer, quality="quarantined")) == ()
    assert select(old, replace(newer, source=None)) == ()
    assert select(old, replace(newer, source=(SOURCE[0], "2"))) == ()
    assert select(old, replace(newer, quality=None)) == ()
    assert resolve_extension(old, SCOPE, {SOURCE}, set()) is None


def test_scope_and_availability_keep_eligible_history_isolated() -> None:
    old = candidate("context")
    newer = replace(
        old,
        record=old.record.model_copy(
            update={"id": uuid4(), "revision": 2, "recorded_at": CUTOFF + timedelta(seconds=1)}
        ),
    )
    assert select(old, newer) == select(old)
    assert select(replace(old, patient_id=uuid4()), replace(old, study_id=uuid4())) == ()
    different_source = ("synthetic:different-origin", SOURCE[1])
    wrong_origin = replace(old, source=different_source)
    assert resolve_extension(wrong_origin, SCOPE, {different_source}, {PRODUCT}) is None


def test_ordering_is_stable_and_conflicting_duplicates_fail_closed() -> None:
    delivery = candidate("delivery", "observed")
    context = candidate("context")
    assert select(delivery, context, delivery) == select(context, delivery)
    with pytest.raises(ValueError, match="Conflicting extension revision"):
        select(context, replace(context, record=context.record.model_copy(update={"id": uuid4()})))
