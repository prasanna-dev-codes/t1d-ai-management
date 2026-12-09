import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from offline_evidence import assess
from stability_study import score, stability


@pytest.mark.parametrize(
    "case", json.loads(Path(__file__).with_name("synthetic-evidence.json").read_text())
)
def test_evidence_cases(case):
    assert (
        assess(case["envelope"], case["expected_artifact"], case["expected_report"])
        == case["decision"]
    )


def test_only_mature_consistent_history_supports_personalization():
    now = datetime(2020, 1, 20)
    history = [
        (now, now - timedelta(days=d), np.array([2.0, -2.0, 2.0, -2.0]))
        for d in [10, 5]
        for _ in range(24)
    ]
    update = np.ones(4)
    assert stability(history, now, update)[0].tolist() == [True, False, True, False]
    delayed = [(now + timedelta(minutes=1), observed, error) for _, observed, error in history]
    assert stability(delayed, now, update)[1] == "sparse"


def test_extreme_outcomes_are_scored_only_after_release():
    rows = [SimpleNamespace(scope="synthetic", targets=[50, 300, 100, 100])] * 2
    pred = np.array([[100.0, 190.0, 80.0, 80.0], [10.0, 190.0, 80.0, 80.0]])
    result = score(rows, pred, pred, [20.0, 20.0, 20.0, 20.0])
    assert result["issued"] == result["withheld"] == 1
    low = result["outcome_strata"]["low"]
    assert low["false_negative"][0] == low["withheld_observed"][0] == 1
    assert low["issued_bias_mg_dl"][0] == 50
    assert low["issued_interval_coverage"][0] == 0
    assert result["outcome_strata"]["high"]["true_positive"][1] == 1


def test_nonfinite_report_has_no_verifiable_identity():
    assert (
        assess({"report": {"mae": float("nan")}}, "a" * 64, "b" * 64) == "report_integrity_failure"
    )
