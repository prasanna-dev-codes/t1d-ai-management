"""Load reviewed persistent references into the existing measured-meal engine."""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import Provenance, WeighingEvidence
from t1d_api.data.service import DataService, audit
from t1d_api.db.session import Database, Scope
from t1d_api.nutrition.calculation import Component, MealPreview, Portion, preview
from t1d_api.nutrition.catalogue import FoodRevision, History
from t1d_api.nutrition.meal_adapter import reviewed_meal
from t1d_api.nutrition.references import NutrientValue, NutritionReference

from .contracts import FoodInput, MealCalculation, MeasuredMeal, ReferenceInput
from .store import check_scope, current, get


def load_inputs(
    session: Session,
    scope: Scope,
    body: MeasuredMeal,
    *,
    lock: bool = False,
) -> tuple[tuple[Component, ...], History[FoodRevision], History[NutritionReference]]:
    foods: History[FoodRevision] = History()
    references: History[NutritionReference] = History()
    components = []
    if lock:
        selections = {("food", row.food_revision) for row in body.components} | {
            ("reference", row.reference_revision) for row in body.components
        }
        locks = sorted(
            f"food_references:{scope.study_id}:{scope.patient_id}:{kind}:identity:"
            f"{get(session, 'food_references', scope, identity, kind).identity}"
            for kind, identity in selections
        )
        for key in locks:
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key}
            )
    for row in body.components:
        food_row = current(session, "food_references", scope, row.food_revision, "food")
        ref_row = current(session, "food_references", scope, row.reference_revision, "reference")
        food = FoodInput.model_validate(food_row.payload)
        ref = ReferenceInput.model_validate(ref_row.payload)
        if (
            ref.food_revision != food_row.id
            or food.review != "approved"
            or ref.review != "approved"
        ):
            raise DataError(422, "INVALID_INPUT")
        # Domain-local identities are the immutable persisted revision UUIDs. V1 stores them as
        # opaque references; the original stable identity/revision pair remains in the catalogue.
        f, r = str(food_row.id), str(ref_row.id)
        if foods.revision(f, 1) is None:
            foods.append(
                FoodRevision(
                    f,
                    1,
                    food_row.recorded_at,
                    food.name,
                    tuple(food.aliases),
                    food.locale,
                    food.preparation,
                    food.ingredient_scope,
                    food.review,
                    food.source,
                    str(food_row.actor_id),
                ),
                predecessor=None,
            )
        if references.revision(r, 1) is None:
            references.append(
                NutritionReference(
                    r,
                    1,
                    ref_row.recorded_at,
                    f,
                    1,
                    ref.publisher,
                    ref.release,
                    ref.item,
                    ref.source,
                    ref.usage_basis,
                    ref.preparation,
                    ref.basis_g,
                    tuple(NutrientValue(**value.model_dump()) for value in ref.nutrients),
                    ref.review,
                    str(ref_row.actor_id),
                ),
                predecessor=None,
            )
        components.append(
            Component(f, 1, r, 1, Portion(row.grams, "g", "weighed", row.source, row.measured_at))
        )
    return tuple(components), foods, references


def present(result: MealPreview) -> MealCalculation:
    def rows(items: tuple[Any, ...]) -> list[dict[str, Any]]:
        return [
            {
                key: str(value)
                if key in {"value", "reference_uncertainty"} and value is not None
                else value
                for key, value in asdict(item).items()
            }
            for item in items
        ]

    return MealCalculation(
        version=result.version,
        components=[rows(item) for item in result.components],
        totals=rows(result.totals),
        complete=result.complete_v1_totals,
    )


def calculate(
    db: Database, scope: Scope, principal: Principal, body: MeasuredMeal, correlation: UUID
) -> MealCalculation:
    with db.sessions.begin() as session:
        check_scope(session, scope, principal, write=False)
        args = load_inputs(session, scope, body)
        result = preview(*args, datetime.now(UTC))
        audit(session, scope, "milestone_d_meal_preview", "meal", None, correlation)
    return present(result)


def confirm(
    db: Database,
    scope: Scope,
    principal: Principal,
    body: MeasuredMeal,
    key: str,
    correlation: UUID,
) -> dict[str, Any]:
    with db.sessions.begin() as session:
        check_scope(session, scope, principal, write=True)
        args = load_inputs(session, scope, body)
        meal = reviewed_meal(
            *args,
            reviewed=body.reviewed,
            cutoff=datetime.now(UTC),
            event_time=body.event_time,
            source_event_ref=body.identity,
            revision=body.revision,
            predecessor=body.predecessor,
            provenance=Provenance(
                source_type="synthetic",
                source_ref="synthetic:fixture",
                source_version="1",
                recorded_at=body.recorded_at,
                transformation_version=body.correction_reason,
                weighing_evidence=tuple(
                    WeighingEvidence(
                        component_index=index,
                        grams=row.grams,
                        food_revision=row.food_revision,
                        reference_revision=row.reference_revision,
                        measured_at=row.measured_at,
                        source=row.source,
                    )
                    for index, row in enumerate(body.components)
                )
                if body.record_measurement_provenance
                else None,
            ),
        )

    def recheck(session: Session, receipt: dict[str, Any]) -> None:
        check_scope(session, scope, principal, write=True)
        load_inputs(session, scope, body, lock=True)

    return DataService(db).ingest(
        scope, principal, "meal", [meal], key, correlation, on_commit=recheck
    )
