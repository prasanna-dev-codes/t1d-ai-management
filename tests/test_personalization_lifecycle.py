from dataclasses import replace
from uuid import uuid4

import pytest
from t1d_api.personalization_lifecycle import Evaluation, ModelRegistration, SyntheticCandidate


def test_synthetic_candidate_lifecycle_never_activates_by_default() -> None:
    baseline = ModelRegistration(uuid4(), "a" * 64)
    candidate = ModelRegistration(uuid4(), "b" * 64)
    lifecycle = SyntheticCandidate(baseline, candidate, uuid4(), (uuid4(),))
    evaluation = Evaluation(uuid4(), uuid4(), baseline, candidate, "c" * 64)
    with pytest.raises(ValueError, match="Independent evaluation"):
        lifecycle.record_evaluation(replace(evaluation, evaluator=lifecycle.submitter))
    with pytest.raises(ValueError, match="model identity mismatch"):
        lifecycle.record_evaluation(replace(evaluation, candidate=baseline))
    evaluated = lifecycle.record_evaluation(evaluation)
    with pytest.raises(ValueError, match="Independent review"):
        evaluated.review(evaluation.evaluator, approved=True)
    rejected = evaluated.review(uuid4(), approved=False)
    with pytest.raises(ValueError, match="activation unavailable"):
        rejected.activate_fixture(enable_synthetic=True)
    assert rejected.retire().state == "retired"

    approved = evaluated.review(uuid4(), approved=True)
    with pytest.raises(ValueError, match="activation unavailable"):
        approved.activate_fixture()
    active = approved.activate_fixture(enable_synthetic=True)
    observed = uuid4()
    monitored = active.monitor(observed)
    assert monitored.monitoring_refs == (observed,)
    with pytest.raises(ValueError, match="new evidence"):
        monitored.monitor(observed)
    restored = monitored.rollback()
    assert restored.state == "rolled_back"
    assert restored.baseline == baseline
    assert restored.retire().state == "retired"
