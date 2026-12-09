from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest
from integration.cycle1_fixtures import NOW, fixture_catalogue
from t1d_api.nutrition.calculation import preview
from t1d_api.nutrition.catalogue import search


def test_reviewed_ambiguous_and_historical_foods() -> None:
    foods, _, _ = fixture_catalogue()
    first = foods.revision("food.fixture_a", 1)
    assert first is not None
    foods.append(replace(first, identity="food.fixture_b", name="Bowl B"), predecessor=None)
    assert search(foods, " ＢＯＷＬ ", "en-IN", NOW).status == "ambiguous"
    with pytest.raises(ValueError, match="STALE_PREDECESSOR"):
        foods.append(replace(first, revision=2), predecessor=None)
    foods.append(
        replace(first, revision=2, review="withdrawn", available_at=NOW + timedelta(days=1)),
        predecessor=1,
    )
    assert search(foods, "bowl", "en-IN", NOW + timedelta(days=1)).status == "matched"
    assert foods.revision("food.fixture_a", 1) == first


def test_mixed_rounding_unknown_and_volume() -> None:
    foods, refs, component = fixture_catalogue()
    result = preview((component, component), foods, refs, NOW)
    assert result.components[0][0].value == Decimal("6.172")
    assert result.totals[0].value == Decimal("12.344")
    assert result.totals[-1].reason == "nutrient_unavailable"
    assert result.complete_v1_totals and result.fpu == "unavailable"
    volume = replace(component, portion=replace(component.portion, unit="cup"))
    assert not preview((component, volume), foods, refs, NOW).complete_v1_totals


def test_withdrawal_blocks_new_preview_and_preserves_history() -> None:
    foods, refs, component = fixture_catalogue()
    first = refs.revision("ref-a", 1)
    assert first is not None
    updated = NOW + timedelta(seconds=1)
    refs.append(replace(first, revision=2, available_at=updated, review="withdrawn"), predecessor=1)
    assert preview((component,), foods, refs, NOW).complete_v1_totals
    assert preview((component,), foods, refs, updated).totals[0].reason == "reference_unavailable"


def test_synthetic_portion_proposal_cannot_confirm_measured_meal() -> None:
    from uuid import UUID

    from t1d_api.data.schemas import Provenance
    from t1d_api.nutrition.estimation import Estimate, PortionProposal, propose_fixture_portion
    from t1d_api.nutrition.meal_adapter import reviewed_meal

    def provider(image: bytes, provenance: str) -> Estimate:
        assert image == b"fixture"
        return Estimate(Decimal("100"), None, "fixture-model", "fixture-prompt", provenance)

    proposal = propose_fixture_portion(
        b"fixture",
        "synthetic:image",
        UUID(int=1),
        provider,
        enabled=True,
        provider_id="fixture",
        provider_version="1",
    )
    assert isinstance(proposal, PortionProposal)
    assert proposal.food_revision_id == UUID(int=1)
    assert proposal.estimate.uncertainty_g is None
    assert proposal.draft_portion(NOW).method == "estimated"
    foods, refs, component = fixture_catalogue()
    payload = Provenance(
        source_type="synthetic",
        source_ref="synthetic:fixture",
        source_version="1",
        recorded_at=NOW,
    )
    estimated = replace(component, portion=proposal.draft_portion(NOW))
    with pytest.raises(ValueError, match="HUMAN_MEASURED_REVIEW_REQUIRED"):
        reviewed_meal(
            (estimated,),
            foods,
            refs,
            reviewed=True,
            cutoff=NOW,
            event_time=NOW,
            source_event_ref="synthetic:meal",
            provenance=payload,
        )
    assert (
        reviewed_meal(
            (component,),
            foods,
            refs,
            reviewed=True,
            cutoff=NOW,
            event_time=NOW,
            source_event_ref="synthetic:meal",
            provenance=payload,
        ).status
        == "confirmed"
    )


def test_synthetic_portion_unavailability_is_explicit() -> None:
    from uuid import UUID

    from t1d_api.nutrition.estimation import PortionUnavailable, propose_fixture_portion

    args = (b"", "synthetic:image", UUID(int=1))
    assert propose_fixture_portion(
        *args,
        provider_id="fixture",
        provider_version="1",
    ) == PortionUnavailable("feature_disabled")
    assert propose_fixture_portion(
        *args,
        enabled=True,
        provider_id="fixture",
        provider_version="1",
    ) == PortionUnavailable("provider_unavailable")


@pytest.mark.parametrize("provenance", ["unreviewed:image", "synthetic:image"])
def test_fixture_estimate_rejects_untrusted_provenance(provenance: str) -> None:
    from uuid import UUID

    from t1d_api.nutrition.estimation import Estimate, propose_fixture_portion

    calls = []

    def provider(image: bytes, provenance: str) -> Estimate:
        calls.append((image, provenance))
        return Estimate(Decimal("100"), None, "fixture-model", "fixture-prompt", "synthetic:other")

    with pytest.raises(ValueError, match="provenance"):
        propose_fixture_portion(
            b"fixture",
            provenance,
            UUID(int=1),
            provider,
            enabled=True,
            provider_id="fixture",
            provider_version="1",
        )
    assert calls == ([(b"fixture", provenance)] if provenance == "synthetic:image" else [])
