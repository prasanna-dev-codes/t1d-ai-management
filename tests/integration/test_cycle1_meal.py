from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import Provenance
from t1d_api.nutrition.meal_adapter import reviewed_meal

from tests.test_nutrition_cycle1 import NOW, fixture_catalogue

from .conftest import Case

pytestmark = pytest.mark.integration


def test_cycle1_mixed_confirmation_idempotency_and_stale_correction(case: Case) -> None:
    foods, refs, component = fixture_catalogue()
    args = {
        "reviewed": True,
        "cutoff": NOW,
        "event_time": NOW,
        "source_event_ref": "cycle1-mixed",
        "provenance": Provenance(
            source_type="synthetic",
            source_ref="synthetic:fixture",
            source_version="1",
            recorded_at=NOW,
        ),
    }
    meal = reviewed_meal((component, component), foods, refs, **args)  # type: ignore[arg-type]
    result = case.service.ingest(case.scope, case.principal, "meal", [meal], "initial", uuid4())
    assert result == case.service.ingest(
        case.scope, case.principal, "meal", [meal], "initial", uuid4()
    )
    new_component = replace(component, portion=replace(component.portion, amount=Decimal(75)))
    corrected = reviewed_meal(
        (component, new_component),
        foods,
        refs,
        revision=2,
        predecessor=UUID(result["meal_ids"][0]),
        **args,  # type: ignore[arg-type]
    )
    case.service.ingest(case.scope, case.principal, "meal", [corrected], "correction", uuid4())
    competing = corrected.model_copy(
        update={"components": meal.components, "nutrition": meal.nutrition}
    )
    with pytest.raises(DataError, match="EVENT_CONFLICT"):
        case.service.ingest(case.scope, case.principal, "meal", [competing], "competing", uuid4())
