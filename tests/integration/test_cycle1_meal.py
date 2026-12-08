from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from functools import partial
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import Provenance
from t1d_api.nutrition.meal_adapter import reviewed_meal

from .conftest import Case
from .cycle1_fixtures import NOW, fixture_catalogue

pytestmark = pytest.mark.integration


def test_cycle1_mixed_confirmation_idempotency_and_stale_correction(case: Case) -> None:
    foods, refs, component = fixture_catalogue()
    build = partial(
        reviewed_meal,
        foods=foods,
        references=refs,
        reviewed=True,
        cutoff=NOW,
        event_time=NOW,
        source_event_ref="cycle1-mixed",
        provenance=Provenance(
            source_type="synthetic",
            source_ref="synthetic:fixture",
            source_version="1",
            recorded_at=NOW,
        ),
    )
    meal = build((component, component))
    result = case.service.ingest(case.scope, case.principal, "meal", [meal], "initial", uuid4())
    assert result == case.service.ingest(
        case.scope, case.principal, "meal", [meal], "initial", uuid4()
    )
    new_component = replace(component, portion=replace(component.portion, amount=Decimal(75)))
    corrected = build(
        (component, new_component),
        revision=2,
        predecessor=UUID(result["meal_ids"][0]),
    )
    competing = build(
        (new_component, new_component),
        revision=2,
        predecessor=UUID(result["meal_ids"][0]),
    )
    start = Barrier(2)

    def submit(which: int) -> str:
        start.wait(timeout=5)
        try:
            case.service.ingest(
                case.scope,
                case.principal,
                "meal",
                [(corrected, competing)[which]],
                f"correction-{which}",
                uuid4(),
            )
        except DataError as error:
            return error.code
        return "committed"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(submit, (0, 1)))
    assert sorted(outcomes) == ["EVENT_CONFLICT", "committed"]
