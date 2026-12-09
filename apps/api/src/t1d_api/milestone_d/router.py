"""Opt-in synthetic Milestone D routes. V1 remains the canonical meal/CGM path."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.data.router import BoundedExactRoute, KeyHeader, PrincipalDep, StudyHeader, database
from t1d_api.data.schemas import CGMReceipt, ExplicitTime, MealReceipt, Opaque
from t1d_api.data.service import audit
from t1d_api.db.session import Scope
from t1d_api.nutrition.estimation import Estimate, PortionUnavailable, propose_fixture_portion
from t1d_api.nutrition.references import NutrientValue, bounded

from .contracts import (
    ContextInput,
    DeliveryInput,
    FoodInput,
    ImportCommit,
    ImportInput,
    ImportPreview,
    MealCalculation,
    MeasuredMeal,
    PortionReviewRequest,
    PortionReviewResult,
    ProductInput,
    ProfileInput,
    RecordKind,
    ReferenceInput,
    ResearchEvidenceReport,
    RevisionPage,
    SettingResolution,
    StoredRevision,
)
from .imports import commit_preview, create_preview
from .meals import calculate, confirm
from .report import evidence_report
from .settings_resolution import lock_records, resolve_setting
from .store import Table, append, check_scope, current, get, list_rows

router = APIRouter(
    prefix="/api/v2/patients/{patient_id}/milestone-d", route_class=BoundedExactRoute
)
Payload = ProductInput | DeliveryInput | ProfileInput | ContextInput | FoodInput | ReferenceInput
_types = {
    "product": ProductInput,
    "delivery": DeliveryInput,
    "profile": ProfileInput,
    "context": ContextInput,
    "food": FoodInput,
    "reference": ReferenceInput,
}


@contextmanager
def faults() -> Iterator[None]:
    try:
        yield
    except IntegrityError as exc:
        raise DataError(409, "EVENT_CONFLICT") from exc
    except SQLAlchemyError as exc:
        raise DataError(503, "DATABASE_UNAVAILABLE") from exc
    except ValueError as exc:
        raise DataError(422, "INVALID_INPUT") from exc


def table_for(kind: str) -> Table:
    return "food_references" if kind in {"food", "reference"} else "patient_extensions"


def validate_links(session: Session, scope: Scope, principal: Principal, body: Payload) -> None:
    if isinstance(body, (DeliveryInput, ContextInput)) and body.source_version is not None:
        approved = session.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM data_sources WHERE study_id=:study "
                "AND source_ref=:source AND source_version=:version "
                "AND source_type='synthetic' AND approved)"
            ),
            {"study": scope.study_id, "source": body.source, "version": body.source_version},
        ).scalar_one()
        if not approved:
            raise DataError(422, "SOURCE_UNAVAILABLE")
    if (
        isinstance(body, FoodInput)
        and body.review == "approved"
        and not body.source.startswith("synthetic:")
    ):
        raise DataError(422, "INVALID_INPUT")
    if isinstance(body, ReferenceInput):
        food = current(session, "food_references", scope, body.food_revision, "food")
        bounded(body.basis_g)
        if len({value.nutrient for value in body.nutrients}) != len(body.nutrients):
            raise DataError(422, "INVALID_INPUT")
        for value in body.nutrients:
            NutrientValue(**value.model_dump())
        if (
            body.preparation != food.payload["preparation"]
            or body.review == "approved"
            and (not body.source.startswith("synthetic:") or food.payload["review"] != "approved")
        ):
            raise DataError(422, "INVALID_INPUT")
    if isinstance(body, (ProductInput, FoodInput, ReferenceInput)):
        if body.review == "withdrawn" and body.predecessor is None:
            raise DataError(422, "INVALID_INPUT")
    if isinstance(body, DeliveryInput):
        product = current(session, "patient_extensions", scope, body.product_revision, "product")
        metadata = ProductInput.model_validate(product.payload)
        if (
            metadata.review != "approved"
            or metadata.available_from > body.event_time
            or metadata.available_until is not None
            and body.event_time >= metadata.available_until
        ):
            raise DataError(422, "INVALID_INPUT")
        if body.predecessor is not None:
            prior = get(session, "patient_extensions", scope, body.predecessor, "delivery")
            if prior.payload["event_kind"] != body.event_kind or prior.payload.get(
                "plan_revision"
            ) != (str(body.plan_revision) if body.plan_revision else None):
                raise DataError(422, "INVALID_INPUT")
            if (
                body.event_kind == "planned"
                and session.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM patient_extensions WHERE study_id=:study "
                        "AND patient_id=:patient AND kind='delivery' "
                        "AND payload->>'plan_revision'=:plan)"
                    ),
                    {"study": scope.study_id, "patient": scope.patient_id, "plan": str(prior.id)},
                ).scalar_one()
            ):
                raise DataError(409, "EVENT_CONFLICT")
        if body.plan_revision:
            plan = current(session, "patient_extensions", scope, body.plan_revision, "delivery")
            if plan.payload["event_kind"] != "planned" or plan.payload["product_revision"] != str(
                body.product_revision
            ):
                raise DataError(422, "INVALID_INPUT")
    if isinstance(body, ProfileInput) and body.status != "pending":
        if Role.CLINICIAN not in principal.roles or body.predecessor is None:
            raise DataError(404, "RESOURCE_UNAVAILABLE")
        old = get(session, "patient_extensions", scope, body.predecessor, "profile")
        submitted = body.model_dump(mode="json")
        reviewed_fields = ("settings", "effective_from", "effective_until")
        if old.actor_id == scope.actor_id or any(
            old.payload[field] != submitted[field] for field in reviewed_fields
        ):
            raise DataError(422, "INVALID_INPUT")
        expected = "pending" if body.status == "approved" else "approved"
        if old.payload["status"] != expected:
            raise DataError(409, "EVENT_CONFLICT")


@router.post("/records/{kind}", response_model=StoredRevision, status_code=201)
def save_record(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    key: KeyHeader,
    kind: RecordKind,
    body: Payload,
) -> StoredRevision:
    if not isinstance(body, _types[kind]):
        raise DataError(422, "INVALID_INPUT")
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=True)
        if kind in {"delivery", "product"}:
            lock_records(session, scope, "insulin")
        if kind == "profile":
            lock_records(session, scope, "profile")
        validate_links(session, scope, principal, body)
        payload = body.model_dump(mode="json")
        # Omit only new optional fields with no evidence to retain old request digests.
        optional = {
            "product": ("available_until",),
            "delivery": ("source_version",),
            "context": ("source_recorded_at", "missing_reason", "source_version"),
        }
        for field in optional.get(kind, ()):
            if payload.get(field) is None:
                payload.pop(field, None)
        return append(
            session,
            table_for(kind),
            scope,
            kind=kind,
            identity=body.identity,
            predecessor=body.predecessor,
            payload=payload,
            key=key,
            correlation=request.state.correlation_id,
        )


@router.get("/records/{kind}", response_model=RevisionPage)
def records(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    kind: RecordKind,
) -> RevisionPage:
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=False)
        rows = list_rows(session, table_for(kind), scope, kind)
        audit(session, scope, "milestone_d_history", kind, None, request.state.correlation_id)
        return RevisionPage(records=rows[:200], truncated=len(rows) > 200)


@router.post("/imports/preview", response_model=ImportPreview, status_code=201)
def preview_import(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    key: KeyHeader,
    body: ImportInput,
) -> ImportPreview:
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=True)
        return create_preview(session, scope, body, key, request.state.correlation_id)


@router.post("/imports/commit", response_model=CGMReceipt, status_code=201)
def import_commit(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    key: KeyHeader,
    body: ImportCommit,
) -> dict[str, Any]:
    with faults():
        return commit_preview(
            database(request),
            Scope(principal.subject_id, study, patient_id),
            principal,
            body,
            key,
            request.state.correlation_id,
        )


@router.get("/imports", response_model=RevisionPage)
def import_history(
    request: Request, patient_id: UUID, study: StudyHeader, principal: PrincipalDep
) -> RevisionPage:
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=False)
        rows = list_rows(session, "patient_extensions", scope, "cgm_commit")
        audit(
            session, scope, "milestone_d_history", "cgm_commit", None, request.state.correlation_id
        )
        return RevisionPage(records=rows[:200], truncated=len(rows) > 200)


@router.post("/meals/preview", response_model=MealCalculation)
def preview_meal(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    body: MeasuredMeal,
) -> MealCalculation:
    with faults():
        return calculate(
            database(request),
            Scope(principal.subject_id, study, patient_id),
            principal,
            body,
            request.state.correlation_id,
        )


@router.post("/meals/confirm", response_model=MealReceipt, status_code=201)
def confirm_meal(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    key: KeyHeader,
    body: MeasuredMeal,
) -> dict[str, Any]:
    with faults():
        return confirm(
            database(request),
            Scope(principal.subject_id, study, patient_id),
            principal,
            body,
            key,
            request.state.correlation_id,
        )


@router.get("/settings/resolution", response_model=SettingResolution)
def setting_resolution(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    name: Opaque,
    effective_at: ExplicitTime,
    historical_cutoff: ExplicitTime | None = None,
) -> SettingResolution:
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=False)
        resolution = resolve_setting(session, scope, name, effective_at, historical_cutoff)
        audit(
            session,
            scope,
            "milestone_d_setting_resolution",
            "profile",
            resolution.revision_id,
            request.state.correlation_id,
        )
        return resolution


def _fixture_portion(image: bytes, provenance: str) -> Estimate:
    return Estimate(Decimal("100"), None, "fixture-v1", "fixture-v1", provenance)


@router.post("/portions/review", response_model=PortionReviewResult)
def review_portion(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    body: PortionReviewRequest,
) -> PortionReviewResult:
    scope = Scope(principal.subject_id, study, patient_id)
    with faults(), database(request).sessions.begin() as session:
        check_scope(session, scope, principal, write=False)
        if request.app.state.synthetic_portions is not True:
            return PortionReviewResult(food_revision=body.food_revision, status="disabled")
        row = get(session, "food_references", scope, body.food_revision, "food")
        lock = f"food_references:{scope.study_id}:{scope.patient_id}:food:identity:{row.identity}"
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": lock}
        )
        try:
            latest = current(session, "food_references", scope, row.id, "food")
        except DataError as failure:
            if failure.code != "EVENT_CONFLICT":
                raise
            return PortionReviewResult(food_revision=body.food_revision, status="unavailable")
        if latest.payload.get("review") != "approved":
            return PortionReviewResult(food_revision=body.food_revision, status="unavailable")
        try:
            proposal = propose_fixture_portion(
                b"synthetic portion fixture v1",
                "synthetic:portion-fixture",
                body.food_revision,
                _fixture_portion,
                enabled=True,
                provider_id="synthetic-fixture",
                provider_version="v1",
            )
        except ValueError:
            return PortionReviewResult(food_revision=body.food_revision, status="failed")
        if isinstance(proposal, PortionUnavailable):
            return PortionReviewResult(food_revision=body.food_revision, status="unavailable")
        audit(
            session, scope, "portion_fixture_review", "food", row.id, request.state.correlation_id
        )
        uncertainty = proposal.estimate.uncertainty_g
        return PortionReviewResult(
            food_revision=body.food_revision,
            status="proposed",
            estimated_grams=str(proposal.estimate.grams),
            uncertainty_grams=None if uncertainty is None else str(uncertainty),
            provider="synthetic-fixture",
            version="v1",
        )


@router.get("/research-evidence", response_model=ResearchEvidenceReport)
def research_evidence(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
) -> ResearchEvidenceReport:
    if request.app.state.synthetic_reports is not True:
        raise DataError(404, "RESOURCE_UNAVAILABLE")
    with faults():
        return evidence_report(
            database(request),
            Scope(principal.subject_id, study, patient_id),
            principal,
            request.state.correlation_id,
        )
