"""Actual paired capture, post-commit custody and an honest pending outcome window."""

from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from t1d_api.data.errors import DataError
from t1d_api.personalization_store import (
    CandidateRegistration,
    CandidateTransition,
    PersonalizationJournal,
)
from t1d_api.synthetic_forecast.outcomes import OutcomeEvaluationRequest
from t1d_api.synthetic_forecast.persistence import ForecastPersistence
from t1d_api.synthetic_forecast.receipts import ReceiptAcknowledgment, acknowledge_receipt

from .conftest import Case
from .test_personalization_journal import delegate, seed_windows


@pytest.mark.integration
@pytest.mark.parametrize("case", ["0009_personalization_journal"], indirect=True)
def test_paired_receipts_and_pending_review(case: Case) -> None:
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "0009_personalization_journal")
    command.upgrade(config, "head")
    # Seed committed readings with the latest measurement five minutes behind the host clock.
    # Move the fixture's last observation into the fresh window before committing it.
    seed_windows(case, latest_age_seconds=15)
    custodian, custody_principal = delegate(case)
    evaluator, evaluator_principal = delegate(case)
    reviewer, review_principal = delegate(case)
    forecasts = ForecastPersistence(case.database, enable_synthetic=True)
    pair = forecasts.capture_pair(case.scope, case.principal, uuid4(), "linear-v1")
    journal = PersonalizationJournal(case.database)
    candidate = journal.register(
        case.scope,
        case.principal,
        CandidateRegistration(baseline_manifest=pair[0], candidate_manifest=pair[1]),
        uuid4(),
    )
    identity = candidate.candidate.identity
    first, second = (
        forecasts.export_evidence(custodian, custody_principal, manifest, uuid4())
        for manifest in pair
    )
    cutoff = first.forecast.inputs.cutoff
    assert cutoff == second.forecast.inputs.cutoff
    assert first.forecast.inputs.readings[-1].event_time < cutoff
    assert [row.target_time for row in first.points] == [row.target_time for row in second.points]
    opportunity = uuid4()

    def payload(index: int) -> ReceiptAcknowledgment:
        export = (first, second)[index]
        return ReceiptAcknowledgment(
            opportunity_id=opportunity,
            scheduled_at=cutoff - timedelta(seconds=1),
            export_audit_id=export.export_audit_id,
            observed_manifest_sha256=export.stored_manifest_sha256,
        )

    with pytest.raises(DataError, match="INDEPENDENT_CUSTODY"):
        acknowledge_receipt(case.database, case.scope, case.principal, pair[0], payload(0), uuid4())
    with pytest.raises(DataError, match="EXPORT_RECEIPT_UNAVAILABLE"):
        acknowledge_receipt(
            case.database, custodian, custody_principal, pair[0], payload(1), uuid4()
        )
    with pytest.raises(DataError, match="RECEIPT_BINDING_INVALID"):
        acknowledge_receipt(
            case.database,
            custodian,
            custody_principal,
            pair[0],
            payload(0).model_copy(update={"observed_manifest_sha256": "f" * 64}),
            uuid4(),
        )
    with pytest.raises(DataError, match="RECEIPT_BINDING_INVALID"):
        acknowledge_receipt(
            case.database,
            custodian,
            custody_principal,
            pair[0],
            payload(0).model_copy(update={"scheduled_at": cutoff - timedelta(minutes=4)}),
            uuid4(),
        )
    receipts = [
        acknowledge_receipt(
            case.database, custodian, custody_principal, manifest, payload(i), uuid4()
        )
        for i, manifest in enumerate(pair)
    ]
    for receipt in receipts:
        assert (
            receipt.export_audit_at <= receipt.committed_release_observed_at <= receipt.received_at
        )
        assert receipt.measurement_anchor < receipt.input_cutoff <= receipt.capture_audit_at
        assert receipt.custodian_id == custodian.actor_id
    with pytest.raises(DataError, match="RECEIPT_ALREADY_RECORDED"):
        acknowledge_receipt(
            case.database, custodian, custody_principal, pair[0], payload(0), uuid4()
        )
    body = OutcomeEvaluationRequest(
        protocol="online-synthetic-paired-outcome-v1",
        baseline_receipt=receipts[0].id,
        candidate_receipt=receipts[1].id,
        expected_revision=1,
    )
    with pytest.raises(DataError, match="INDEPENDENT_EVALUATOR"):
        journal.evaluate_outcomes(custodian, custody_principal, identity, body, uuid4())
    with pytest.raises(DataError, match="OUTCOME_FORECAST_PAIR_MISMATCH"):
        journal.evaluate_outcomes(
            evaluator,
            evaluator_principal,
            identity,
            body.model_copy(update={"baseline_receipt": receipts[1].id}),
            uuid4(),
        )
    with pytest.raises(DataError, match="OUTCOME_REVIEW_WINDOW_OPEN"):
        journal.evaluate_outcomes(evaluator, evaluator_principal, identity, body, uuid4())
    with pytest.raises(DataError, match="PERSONALIZATION_TRANSITION_UNAVAILABLE"):
        journal.advance(
            reviewer,
            review_principal,
            identity,
            CandidateTransition(expected_revision=1, action="activate_outcomes"),
            uuid4(),
        )
    assert len(journal.history(case.scope, case.principal, identity, uuid4())) == 1
    with case.admin.begin() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM synthetic_forecast_receipts")
            ).scalar_one()
            == 2
        )
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM audit_events WHERE action='forecast_receipt' "
                    "AND outcome='recorded'"
                )
            ).scalar_one()
            == 2
        )
        assert not connection.execute(
            text(
                "SELECT has_table_privilege('t1d_runtime','synthetic_forecast_receipts','UPDATE') "
                "OR has_table_privilege('t1d_runtime','synthetic_forecast_receipts','DELETE')"
            )
        ).scalar_one()
        connection.execute(
            text(
                "ALTER TABLE synthetic_forecast_receipts DISABLE TRIGGER "
                "immutable_synthetic_receipts"
            )
        )
        connection.execute(text("UPDATE synthetic_forecast_receipts SET digest=repeat('0',64)"))
    with pytest.raises(DataError, match="RECEIPT_INTEGRITY_FAILURE"):
        journal.evaluate_outcomes(evaluator, evaluator_principal, identity, body, uuid4())
    with pytest.raises(RuntimeError, match="receipts are populated"):
        command.downgrade(config, "0009_personalization_journal")
