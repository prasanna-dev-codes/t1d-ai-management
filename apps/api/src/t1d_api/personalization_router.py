"""Test-only synthetic candidate journal routes."""

from uuid import UUID

from fastapi import APIRouter, Request

from t1d_api.data.router import BoundedExactRoute, PrincipalDep, StudyHeader, database
from t1d_api.data.service import audit_protected_rejection
from t1d_api.db.session import Scope
from t1d_api.milestone_d.router import faults
from t1d_api.personalization_store import (
    CandidateHistory,
    CandidateRegistration,
    CandidateRevision,
    CandidateTransition,
    PersonalizationJournal,
)
from t1d_api.synthetic_forecast.outcomes import OutcomeEvaluationRequest

router = APIRouter(
    prefix="/api/v2/patients/{patient_id}/synthetic-personalization",
    route_class=BoundedExactRoute,
)


@router.post("", response_model=CandidateRevision, status_code=201)
def register(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    body: CandidateRegistration,
) -> CandidateRevision:
    with faults():
        return PersonalizationJournal(database(request)).register(
            Scope(principal.subject_id, study, patient_id),
            principal,
            body,
            request.state.correlation_id,
        )


@router.get("/{identity}", response_model=CandidateHistory)
def history(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    identity: UUID,
) -> CandidateHistory:
    with faults():
        return CandidateHistory(
            revisions=PersonalizationJournal(database(request)).history(
                Scope(principal.subject_id, study, patient_id),
                principal,
                identity,
                request.state.correlation_id,
            )
        )


@router.post("/{identity}/transitions", response_model=CandidateRevision)
def advance(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    identity: UUID,
    body: CandidateTransition,
) -> CandidateRevision:
    with faults():
        return PersonalizationJournal(database(request)).advance(
            Scope(principal.subject_id, study, patient_id),
            principal,
            identity,
            body,
            request.state.correlation_id,
        )


@router.post("/{identity}/outcome-evaluation", response_model=CandidateRevision)
def evaluate_outcomes(
    request: Request,
    patient_id: UUID,
    study: StudyHeader,
    principal: PrincipalDep,
    identity: UUID,
    body: OutcomeEvaluationRequest,
) -> CandidateRevision:
    db = database(request)
    correlation = request.state.correlation_id
    with faults(), audit_protected_rejection(db, principal.subject_id, correlation):
        return PersonalizationJournal(db).evaluate_outcomes(
            Scope(principal.subject_id, study, patient_id), principal, identity, body, correlation
        )
