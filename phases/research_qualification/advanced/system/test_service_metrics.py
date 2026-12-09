from statistics import median

import pytest
from service_metrics import _count, _plan_nodes, _samples, _timed, distribution


def test_distribution_promotes_tail_statistics_only_at_declared_sample_sizes():
    assert distribution([1, 2, 3]) == {"median": 2.0, "p95": None, "p99": None}
    assert distribution(list(range(1, 101))) == {"median": 50.5, "p95": 95.0, "p99": 99.0}


def test_query_plan_output_only_contains_operation_and_index_names():
    plan = {
        "Node Type": "Limit",
        "Filter": "private",
        "Plans": [
            {"Node Type": "Index Scan", "Index Name": "fixture_idx", "Index Cond": "private"}
        ],
    }
    assert _plan_nodes(plan) == [{"node": "Limit"}, {"node": "Index Scan", "index": "fixture_idx"}]


def test_observer_preserves_return_and_failure_outcomes():
    def operation(success):
        _count()
        if success:
            return "ok"
        raise LookupError("fictional fault")

    name = "test.operation"
    wrapped = _timed(operation, name)
    try:
        assert wrapped(True) == "ok"
        with pytest.raises(LookupError):
            wrapped(False)
        for state in ["returned", "raised"]:
            assert median(v[2] for v in _samples[name + "." + state]) == 1
    finally:
        for state in ["returned", "raised"]:
            _samples.pop(name + "." + state, None)
