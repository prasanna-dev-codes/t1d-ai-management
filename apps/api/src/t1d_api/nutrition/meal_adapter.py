"""Project a reviewed domain preview onto the existing V1 meal contract."""

from datetime import datetime
from uuid import UUID

from t1d_api.data.schemas import ComponentInput, MealInput, NutritionInput, Provenance

from .calculation import Component, Total, preview
from .catalogue import FoodRevision, History
from .references import NutritionReference


def _nutrition(row: tuple[Total, ...], reference: str, version: str) -> NutritionInput:
    values = {total.nutrient: total for total in row}
    return NutritionInput.model_validate(
        {
            field: values[field].value
            for field in ("carbohydrate_g", "protein_g", "fat_g", "energy_kcal")
        }
        | {
            "reference_ref": reference,
            "method_version": version,
            "uncertainty_status": "unknown",
        }
    )


def reviewed_meal(
    components: tuple[Component, ...],
    foods: History[FoodRevision],
    references: History[NutritionReference],
    *,
    reviewed: bool,
    cutoff: datetime,
    event_time: datetime,
    source_event_ref: str,
    provenance: Provenance,
    revision: int = 1,
    predecessor: UUID | None = None,
) -> MealInput:
    if not reviewed or any(component.portion.method != "weighed" for component in components):
        raise ValueError("HUMAN_MEASURED_REVIEW_REQUIRED")
    result = preview(components, foods, references, cutoff)
    if not result.complete_v1_totals:
        raise ValueError("COMPLETE_NUTRITION_REQUIRED")
    payload = []
    for component, totals in zip(components, result.components, strict=True):
        food = foods.revision(component.food_id, component.food_revision)
        assert food is not None
        payload.append(
            ComponentInput(
                food_label=food.name,
                food_reference_id=f"{food.identity}:rev:{food.revision}",
                portion_value=component.portion.amount
                * (1000 if component.portion.unit == "kg" else 1),
                portion_unit="g",
                status="confirmed",
                nutrition=_nutrition(
                    totals,
                    f"{component.reference_id}:rev:{component.reference_revision}",
                    result.version,
                ),
            )
        )
    return MealInput(
        source_event_ref=source_event_ref,
        event_time=event_time,
        provenance=provenance,
        revision=revision,
        supersedes_id=predecessor,
        status="confirmed",
        components=payload,
        nutrition=_nutrition(result.totals, source_event_ref, result.version),
    )
