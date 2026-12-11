"""Test-only transport over the durable synthetic forecast service."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.exc import SQLAlchemyError

from t1d_api.auth import Principal, require_principal
from t1d_api.data.errors import DataError
from t1d_api.data.router import BoundedExactRoute
from t1d_api.data.service import audit_protected_rejection
from t1d_api.db.session import Scope
from t1d_api.synthetic_forecast.contracts import (
    FEATURE_VERSION,
    ForecastContract,
    ForecastPoint,
    Profile,
)
from t1d_api.synthetic_forecast.engine import Abstain
from t1d_api.synthetic_forecast.manifest import ARTIFACT_SHA256
from t1d_api.synthetic_forecast.persistence import (
    POLICY,
    ForecastEvidenceExport,
    ForecastPersistence,
)
from t1d_api.synthetic_forecast.receipts import (
    ForecastReceipt,
    ReceiptAcknowledgment,
    acknowledge_receipt,
)

router = APIRouter(
    prefix="/api/v1/patients/{patient_id}/synthetic-forecasts",
    route_class=BoundedExactRoute,
    tags=["synthetic-research-forecast"],
)
PrincipalDep = Annotated[Principal, Depends(require_principal)]
Study = Annotated[UUID, Header(alias="X-Study-ID")]

INPUT_ABSTENTIONS = {
    "NO_CGM_HISTORY",
    "CGM_QUALITY_UNRESOLVED",
    "AMBIGUOUS_CGM_SENSORS",
    "STALE_CGM",
    "INSUFFICIENT_CGM_HISTORY",
    "IRREGULAR_CGM_GRID",
    "MISSING_CGM_VALUE",
    "NONFINITE_FEATURES",
    "INVALID_CANONICAL_CGM",
    "FORECAST_OUTSIDE_MODEL_DOMAIN",
}


class SyntheticForecastCapture(ForecastContract):
    version: Literal["synthetic-forecast-v1"]
    profile: Profile = "persistence-v1"


class SyntheticForecastResponse(ForecastContract):
    version: Literal["synthetic-forecast-v1"] = "synthetic-forecast-v1"
    scope: Literal["disposable-synthetic-research"] = "disposable-synthetic-research"
    feature_version: Literal["cgm12-five-minute-age-aware-v1"] = FEATURE_VERSION
    cadence_minutes: Literal[5] = 5
    artifact_sha256: str = ARTIFACT_SHA256
    retention_policy: Literal["synthetic-forecast-retention-v1"] = POLICY
    uncertainty_method: Literal["synthetic-patient-max-split-residual-v1"] = (
        "synthetic-patient-max-split-residual-v1"
    )
    operation: Literal["capture", "replay"]
    status: Literal["forecast", "abstained"]
    manifest_id: UUID | None
    points: list[ForecastPoint]
    reason: str | None


@router.post("", response_model=SyntheticForecastResponse)
def capture(
    request: Request,
    patient_id: UUID,
    study: Study,
    principal: PrincipalDep,
    body: SyntheticForecastCapture,
) -> SyntheticForecastResponse:
    service: ForecastPersistence = request.app.state.synthetic_forecasts
    scope = Scope(principal.subject_id, study, patient_id)
    try:
        identity, points = service.capture(
            scope, principal, request.state.correlation_id, profile=body.profile
        )
    except Abstain as failure:
        reason = str(failure)
        if reason not in INPUT_ABSTENTIONS:
            raise DataError(503, "FORECAST_UNAVAILABLE") from None
        # Input-dependent abstention is a response too. Recheck the scope after capture.
        try:
            service.release_abstention(scope, principal, request.state.correlation_id)
        except SQLAlchemyError:
            raise DataError(503, "FORECAST_UNAVAILABLE") from None
        return SyntheticForecastResponse(
            operation="capture", status="abstained", manifest_id=None, points=[], reason=reason
        )
    except (OSError, ValueError, SQLAlchemyError):
        raise DataError(503, "FORECAST_UNAVAILABLE") from None
    return SyntheticForecastResponse(
        operation="capture", status="forecast", manifest_id=identity, points=points, reason=None
    )


@router.post("/{manifest_id}/replay", response_model=SyntheticForecastResponse)
def replay(
    request: Request, patient_id: UUID, study: Study, principal: PrincipalDep, manifest_id: UUID
) -> SyntheticForecastResponse:
    service: ForecastPersistence = request.app.state.synthetic_forecasts
    scope = Scope(principal.subject_id, study, patient_id)
    try:
        points = service.replay(scope, principal, manifest_id, request.state.correlation_id)
    except (OSError, ValueError, SQLAlchemyError):
        raise DataError(503, "FORECAST_UNAVAILABLE") from None
    return SyntheticForecastResponse(
        operation="replay", status="forecast", manifest_id=manifest_id, points=points, reason=None
    )


@router.post("/{manifest_id}/evidence", response_model=ForecastEvidenceExport)
def export_evidence(
    request: Request, patient_id: UUID, study: Study, principal: PrincipalDep, manifest_id: UUID
) -> ForecastEvidenceExport:
    service: ForecastPersistence = request.app.state.synthetic_forecasts
    correlation = request.state.correlation_id
    try:
        with audit_protected_rejection(service.database, principal.subject_id, correlation):
            return service.export_evidence(
                Scope(principal.subject_id, study, patient_id), principal, manifest_id, correlation
            )
    except (OSError, ValueError, SQLAlchemyError):
        raise DataError(503, "FORECAST_UNAVAILABLE") from None


class SyntheticForecastPair(ForecastContract):
    baseline_manifest: UUID
    candidate_manifest: UUID


@router.post("/paired", response_model=SyntheticForecastPair)
def capture_pair(
    request: Request,
    patient_id: UUID,
    study: Study,
    principal: PrincipalDep,
    body: SyntheticForecastCapture,
) -> SyntheticForecastPair:
    service: ForecastPersistence = request.app.state.synthetic_forecasts
    try:
        baseline, candidate = service.capture_pair(
            Scope(principal.subject_id, study, patient_id),
            principal,
            request.state.correlation_id,
            body.profile,
        )
    except Abstain as failure:
        reason = str(failure)
        if reason in INPUT_ABSTENTIONS:
            raise DataError(422, reason) from None
        raise DataError(503, "FORECAST_UNAVAILABLE") from None
    except (OSError, ValueError, SQLAlchemyError):
        raise DataError(503, "FORECAST_UNAVAILABLE") from None
    return SyntheticForecastPair(baseline_manifest=baseline, candidate_manifest=candidate)


@router.post("/{manifest_id}/receipt", response_model=ForecastReceipt, status_code=201)
def record_receipt(
    request: Request,
    patient_id: UUID,
    study: Study,
    principal: PrincipalDep,
    manifest_id: UUID,
    body: ReceiptAcknowledgment,
) -> ForecastReceipt:
    service: ForecastPersistence = request.app.state.synthetic_forecasts
    try:
        return acknowledge_receipt(
            service.database,
            Scope(principal.subject_id, study, patient_id),
            principal,
            manifest_id,
            body,
            request.state.correlation_id,
        )
    except (OSError, ValueError, SQLAlchemyError):
        raise DataError(503, "FORECAST_RECEIPT_UNAVAILABLE") from None
