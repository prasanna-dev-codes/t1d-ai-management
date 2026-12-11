import csv
import gzip
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from build_inputs import labels
from reliability import candidate_points, distances, fit_ref, low_runs, selection_summary
from t1d_forecasting.datasets import OfflineEvent, SourceData


def rows():
    people = np.array([0, 0, 0, 1, 1, 1])
    start = np.array([90.0, 110.0, 130.0, 150.0, 170.0, 190.0])
    trend = np.array([-30.0, -15.0, 0.0, 5.0, 15.0, 20.0])
    points = np.repeat(start[:, None], 4, axis=1) + 4
    return {
        "person": people,
        "last": start,
        "trend": trend,
        "std": np.arange(6.0) + 1,
        "point": points,
        "target": points + 20,
        "radius": np.full_like(points, 15.0),
        "short": start + 1,
    }


def test_support_decision_uses_only_information_at_issue():
    d = rows()
    centre, spread, cuts, _ = fit_ref(d)
    changed = {**d, "target": np.full((6, 4), 20.0), "short": np.full(6, 400.0)}
    for name, score in distances(d, centre, spread).items():
        np.testing.assert_array_equal(score, distances(changed, centre, spread)[name])
        issued = score <= cuts[name][0]
        result = selection_summary(changed, issued)
        assert result["issued"] + result["withheld"] == len(issued)
        assert result["outcomes"][0]["eligible_low_windows"] == 6
        assert result["outcomes"][0]["by_outcome"]["low"]["issued"] == int(issued.sum())
    np.testing.assert_array_equal(
        candidate_points(d)["damped_trend_blend"], candidate_points(changed)["damped_trend_blend"]
    )


def test_run_count_deduplicates_only_within_the_same_participant():
    result = low_runs(
        np.array(["a", "a", "b", "b"]),
        np.array(["time", "time", "time", ""]),
        np.array([68.0, 71.0, 80.0, 65.0]),
        np.array([64.0, 69.0, 67.0, 100.0]),
        np.array([True] * 4),
    )
    assert result["issued_distinct_low_runs"] == 2
    assert result["issued_low_windows"] == 3
    assert result["detected_distinct_low_runs"] == 1
    assert result["issued_point_false_positive_windows"] == 1
    with pytest.raises(ValueError, match="known"):
        low_runs(np.array(["a"]), np.array([""]), np.array([80]), np.array([60]), np.array([True]))


def test_short_target_never_bridges_a_gap():
    start = datetime(2020, 1, 1, tzinfo=UTC)
    events = []
    for offset in [*range(10), *range(12, 42)]:
        t = start + timedelta(minutes=offset * 5)
        events.append(
            OfflineEvent(
                "uom",
                "fiction",
                "study",
                "glucose",
                t,
                t.isoformat(),
                60.0,
                "mg/dL",
                "f" * 64,
                offset,
            )
        )
    mapping = labels([SourceData(tuple(events), 0, "f" * 64)], 5)
    assert ("uom", "fiction", "study", start) not in mapping
    values, runs, valid, history = mapping[("uom", "fiction", "study", start + timedelta(hours=1))]
    assert valid and history == 1 and len(set(runs)) == 1
    np.testing.assert_array_equal(values, [60.0] * 5)


def test_no_support_with_zero_training_spread():
    d = rows()
    with pytest.raises(ValueError, match="support"):
        fit_ref({**d, "std": np.zeros(len(d["std"]))})


def test_published_summary_matches_the_study_tables():
    root = Path(__file__).with_name("results")
    published = json.loads(gzip.decompress((root / "aggregate.json.gz").read_bytes()))
    assert not published["clinical_use_authorized"]
    assert not published["candidate_transfer_gate"]
    assert len(published["support_transfer_gate"]) == 8
    assert not any(published["support_transfer_gate"].values())
    assert "T1GDUJA5" not in published["cohorts"]
    with (root / "cohort-horizon.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(published["cohorts"]) * 4 * 3
    match = next(
        r
        for r in rows
        if r["cohort"] == "ManchesterWarm5" and r["minutes"] == "120" and r["method"] == "frozen"
    )
    assert [
        int(match[k])
        for k in (
            "eligible",
            "issued",
            "issued_low_windows",
            "issued_distinct_low_runs",
            "detected_distinct_low_runs",
        )
    ] == [28355, 28350, 590, 371, 0]
