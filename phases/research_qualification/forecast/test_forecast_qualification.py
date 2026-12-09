"""Synthetic regression tests for independent offline evaluation."""

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from compare import calibrate, quantile, scores, weights
from opportunities import audit_opportunities


def test_participant_mass_and_quantiles():
    people = np.array(["a", "a", "a", "b"])
    mass = weights(people)
    assert mass[:3].sum() == pytest.approx(mass[3])
    assert quantile(np.array([0.0, 0.0, 0.0, 100.0]), mass, 0.9) == 100.0
    with pytest.raises(ValueError):
        scores(np.ones((3, 4)), np.ones((4, 4)), np.ones(3), people)


def test_calibration_uses_participants_and_scopes_variability():
    groups = np.array(["first", "first", "second", "second"])
    target = np.tile(np.array([1, 1, 9, 9])[:, None], (1, 4))
    _, radius = calibrate(target, np.zeros_like(target), np.arange(4), groups)
    np.testing.assert_equal(radius[1], np.repeat(1.0, 4))
    np.testing.assert_equal(radius[2], np.repeat(9.0, 4))


@pytest.fixture
def case():
    path = Path(__file__).resolve().parents[2] / "phase-06-forecasting/tests/test_prospective.py"
    spec = importlib.util.spec_from_file_location("phase06_shadow_test_fixture", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.fixture()


def audit(case, **kwargs):
    return audit_opportunities(
        case.protocol,
        case.log.protocol_sha256,
        case.log,
        case.receipts,
        case.observations,
        **kwargs,
    )


def test_omitting_hard_opportunity_preserves_denominator(case):
    # Make the first opportunity uniquely hard independently of its model receipt.
    selected = case.log.forecasts[0]
    target = selected.points[0].target_time
    obs = case.observations.model_copy(
        update={
            "readings": tuple(
                r.model_copy(update={"value": 400.0})
                if r.event_time == target and r.participant == selected.participant
                else r
                for r in case.observations.readings
            )
        }
    )
    shortened = replace(
        case,
        observations=obs,
        log=case.log.model_copy(update={"forecasts": case.log.forecasts[1:]}),
    )
    report = audit(shortened)
    group = report["groups"]["abbott-fixture"]
    assert (group["scheduled_nonwithdrawn"], group["issued"], group["unissued"]) == (10, 9, 1)
    assert report["primary_engineering_gates_met"] is False
    assert group["statuses"]["orphan-receipt"] == 1
    rates = group["excursion_by_status"]
    assert (
        rates["unissued"]["30"]["participant_balanced_persistence_mae"]
        > rates["issued"]["30"]["participant_balanced_persistence_mae"]
    )


def test_withdrawal_requires_custodian_to_remove_all_evidence(case):
    person = case.protocol.enrollments[0].participant
    with pytest.raises(ValueError, match="custodian"):
        audit(case, withdrawn=frozenset({person}))

    def remove(model, field):
        return model.model_copy(
            update={field: tuple(r for r in getattr(model, field) if r.participant != person)}
        )

    filtered = replace(
        case,
        log=remove(case.log, "forecasts"),
        receipts=remove(case.receipts, "receipts"),
        observations=remove(case.observations, "readings"),
    )
    group = audit(filtered, withdrawn=frozenset({person}))["groups"]["abbott-fixture"]
    assert (group["scheduled_nonwithdrawn"], group["withdrawn_scheduled"]) == (8, 2)
