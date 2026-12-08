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
