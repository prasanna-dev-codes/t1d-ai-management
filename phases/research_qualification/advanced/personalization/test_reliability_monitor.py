from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
from monitor_scenarios import FIXTURE, run
from personalization_monitor import monitor
from t1d_api.personalization_store import CandidateTransition


@pytest.mark.parametrize("scenario", FIXTURE["scenarios"], ids=lambda s: s["name"])
def test_research_monitor_scenarios(scenario):
    result = run(scenario)
    assert result["half_permitted_with_insufficient_support"] == 0
    assert result["final"] == scenario["expected_final"]
    assert bool(result["fallback_transitions"]) == scenario["ever_fallback_after_half"]


def test_late_labels_and_reserved_rows_cannot_authorize_adaptation():
    start = datetime(2020, 1, 1, tzinfo=UTC)
    times = [start + timedelta(hours=2 * i) for i in range(24)]
    rows = [
        SimpleNamespace(
            scope="fictional",
            cutoff=t,
            label_end=t + timedelta(hours=2),
            label_available_at=t + timedelta(days=20) if i % 2 == 0 else t,
            partition="testing" if i % 2 else "observation",
        )
        for i, t in enumerate(times)
    ]
    assert not monitor(rows, np.full((24, 4), -1))[0].any()
    with pytest.raises(ValueError, match="chronological"):
        monitor(rows[::-1], np.zeros((24, 4)))


def test_fixture_is_compatible_with_authorized_journal_transition_shape():
    example = CandidateTransition.model_validate(
        FIXTURE["journal_schema_example_for_authorized_reviewer_only"]
    )
    assert example.action == "rollback" and example.rollback_reason == "monitoring_concern"
    assert not FIXTURE["writes_to_journal"]
