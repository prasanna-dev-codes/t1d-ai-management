"""Versioned, attributable nutrient values for isolated research fixtures."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

from .catalogue import Review

Nutrient = Literal["carbohydrate_g", "protein_g", "fat_g", "energy_kcal", "sodium_mg"]
NUTRIENTS: tuple[Nutrient, ...] = (
    "carbohydrate_g",
    "protein_g",
    "fat_g",
    "energy_kcal",
    "sodium_mg",
)


def bounded(value: Decimal) -> Decimal:
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or value < 0 or value > 100000 or exponent < -6:
        raise ValueError("Invalid bounded Decimal")
    return value


@dataclass(frozen=True)
class NutrientValue:
    nutrient: Nutrient
    value: Decimal | None
    missing: Literal["not_reported", "not_measured"] | None = None
    uncertainty: Decimal | None = None

    def __post_init__(self) -> None:
        if (self.value is None) != (self.missing is not None):
            raise ValueError("Value and missingness disagree")
        if self.value is not None:
            bounded(self.value)
        if self.uncertainty is not None:
            if self.value is None:
                raise ValueError("Uncertainty needs a reported value")
            bounded(self.uncertainty)


@dataclass(frozen=True)
class NutritionReference:
    identity: str
    revision: int
    available_at: datetime
    food_identity: str
    food_revision: int
    publisher: str
    release: str
    item: str
    source: str
    usage_basis: str
    preparation: str
    basis_g: Decimal
    nutrients: tuple[NutrientValue, ...]
    review: Review
    reviewer: str | None = None

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (
                self.food_identity,
                self.publisher,
                self.release,
                self.item,
                self.source,
                self.usage_basis,
                self.preparation,
            )
        ):
            raise ValueError("Nutrition reference provenance is incomplete")
        if not bounded(self.basis_g) or self.food_revision < 1:
            raise ValueError("Invalid basis or food revision")
        if len({value.nutrient for value in self.nutrients}) != len(self.nutrients):
            raise ValueError("Duplicate nutrient reference")
        if self.review != "provisional" and not (self.reviewer or "").strip():
            raise ValueError("Reviewed references require an actor")
