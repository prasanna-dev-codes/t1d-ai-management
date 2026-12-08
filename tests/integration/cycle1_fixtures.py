from datetime import UTC, datetime
from decimal import Decimal

from t1d_api.nutrition.calculation import Component, Portion
from t1d_api.nutrition.catalogue import FoodRevision, History
from t1d_api.nutrition.references import NUTRIENTS, NutrientValue, NutritionReference

NOW = datetime(2020, 1, 1, tzinfo=UTC)


def fixture_catalogue() -> tuple[History[FoodRevision], History[NutritionReference], Component]:
    foods: History[FoodRevision] = History()
    refs: History[NutritionReference] = History()
    foods.append(
        FoodRevision(
            "food.fixture_a",
            1,
            NOW,
            "Fixture bowl A",
            ("bowl",),
            "en-IN",
            "steamed",
            "Recipe A",
            "approved",
            "Synthetic",
            "Reviewer",
        ),
        predecessor=None,
    )
    refs.append(
        NutritionReference(
            "ref-a",
            1,
            NOW,
            "food.fixture_a",
            1,
            "Fixture",
            "2020",
            "A",
            "synthetic:row",
            "Engineering only",
            "steamed",
            Decimal(100),
            tuple(
                NutrientValue(
                    key,
                    Decimal("12.345") if key != "sodium_mg" else None,
                    None if key != "sodium_mg" else "not_reported",
                )
                for key in NUTRIENTS
            ),
            "approved",
            "Reviewer",
        ),
        predecessor=None,
    )
    selected = Component(
        "food.fixture_a", 1, "ref-a", 1, Portion(Decimal("50"), "g", "weighed", "Scale", NOW)
    )
    return foods, refs, selected
