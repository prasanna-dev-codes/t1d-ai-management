"""Deterministic portion calculation; domain output only."""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Literal

from .catalogue import FoodRevision, History, require_clock
from .references import NUTRIENTS, Nutrient, NutritionReference, bounded

VERSION = "mass-ratio-half-even-v1"
_QUANTUM = Decimal("0.001")
_FACTOR = {"g": Decimal(1), "kg": Decimal(1000)}
Reason = Literal["reference_unavailable", "nutrient_unavailable", "portion_unavailable"]


@dataclass(frozen=True)
class Portion:
    amount: Decimal
    unit: str
    method: Literal["weighed", "estimated"]
    source: str
    measured_at: datetime

    def __post_init__(self) -> None:
        if not bounded(self.amount) or not self.source.strip():
            raise ValueError("Invalid portion")
        require_clock(self.measured_at)


@dataclass(frozen=True)
class Component:
    food_id: str
    food_revision: int
    reference_id: str
    reference_revision: int
    portion: Portion


@dataclass(frozen=True)
class Total:
    nutrient: Nutrient
    value: Decimal | None
    reason: Reason | None
    reference_uncertainty: Decimal | None = None


@dataclass(frozen=True)
class MealPreview:
    version: str
    components: tuple[tuple[Total, ...], ...]
    totals: tuple[Total, ...]
    fpu: Literal["unavailable"] = "unavailable"

    @property
    def complete_v1_totals(self) -> bool:
        return all(
            total.value is not None for total in self.totals if total.nutrient != "sodium_mg"
        )


def preview(
    components: tuple[Component, ...],
    foods: History[FoodRevision],
    references: History[NutritionReference],
    cutoff: datetime,
) -> MealPreview:
    require_clock(cutoff)
    if not 1 <= len(components) <= 50:
        raise ValueError("Expected 1–50 meal components")
    rows = []
    with localcontext() as ctx:
        ctx.prec = 40
        for component in components:
            food = foods.at(component.food_id, cutoff)
            ref = references.at(component.reference_id, cutoff)
            factor = _FACTOR.get(component.portion.unit)
            if factor is None or component.portion.measured_at > cutoff:
                rows.append(tuple(Total(key, None, "portion_unavailable") for key in NUTRIENTS))
                continue
            if (
                not food
                or not ref
                or food.review != "approved"
                or ref.review != "approved"
                or food.revision != component.food_revision
                or ref.revision != component.reference_revision
                or (ref.food_identity, ref.food_revision) != (food.identity, food.revision)
                or ref.preparation != food.preparation
            ):
                rows.append(tuple(Total(key, None, "reference_unavailable") for key in NUTRIENTS))
                continue
            ratio = component.portion.amount * factor / ref.basis_g
            values = {value.nutrient: value for value in ref.nutrients}
            row = []
            for key in NUTRIENTS:
                value = values.get(key)
                if value is None or value.value is None:
                    row.append(Total(key, None, "nutrient_unavailable"))
                    continue
                estimate = (value.value * ratio).quantize(_QUANTUM, rounding=ROUND_HALF_EVEN)
                uncertainty = value.uncertainty
                scaled = (
                    (uncertainty * ratio).quantize(_QUANTUM, rounding=ROUND_HALF_EVEN)
                    if uncertainty is not None and component.portion.method == "weighed"
                    else None
                )
                row.append(Total(key, estimate, None, scaled))
            rows.append(tuple(row))
        totals = []
        for key, column in zip(NUTRIENTS, zip(*rows, strict=True), strict=True):
            missing = next((item for item in column if item.value is None), None)
            if missing:
                totals.append(Total(key, None, missing.reason))
            else:
                totals.append(
                    Total(
                        key,
                        sum((item.value for item in column if item.value is not None), Decimal(0)),
                        None,
                    )
                )
    return MealPreview(VERSION, tuple(rows), tuple(totals))
