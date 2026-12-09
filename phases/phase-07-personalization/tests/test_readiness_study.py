"""Regression tests for temporal separation, sparse onboarding and paired measurement."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from artifact import InferenceArtifact
from readiness_study import fixed_predictions, locked_profile, observation, paired_summary, study
from t1d_forecasting.datasets import OfflineEvent, SourceData
from test_adaptation import START, row


def test_fixed_period_excludes_late_missing_test_and_future_labels() -> None:
    mature = [row(i) for i in range(24)]
    excluded = [
        replace(row(24), label_available_at=START + timedelta(days=4)),
        replace(row(25), label_available_at=None),
        row(26, partition="testing"),
        row(71),  # Outcome matures after the three-day landmark.
        row(90),
        row(336),
    ]
    rows = mature + excluded
    points = np.full((len(rows), 4), 100.0)
    predicted, count = fixed_predictions(rows, points, START, 3, [len(rows) - 1])
    assert count == 24
    np.testing.assert_array_equal(predicted, [[110.0] * 4])
    changed = mature + [replace(r, targets=(900.0,) * 4) for r in excluded]
    again, _ = fixed_predictions(changed, points, START, 3, [len(rows) - 1])
    np.testing.assert_array_equal(predicted, again)
    sparse, count = fixed_predictions(rows[1:], points[1:], START, 3, [len(rows) - 2])
    assert count == 23
    np.testing.assert_array_equal(sparse, [[100.0] * 4])
    with pytest.raises(ValueError, match="common post-observation"):
        fixed_predictions(rows, points, START, 3, [0])
    with pytest.raises(ValueError, match="Single participant"):
        fixed_predictions(
            mature + [replace(row(336), participant="other")], points[:25], START, 3, [24]
        )


def event(minutes: int, person: str = "synthetic") -> OfflineEvent:
    stamp = START + timedelta(minutes=minutes)
    return OfflineEvent(
        "ohio",
        person,
        "training",
        "glucose",
        stamp,
        str(stamp),
        100.0,
        "mg/dL",
        "a" * 64,
        minutes + 1,
    )


def test_slot_occupancy_counts_edges_duplicates_and_context_availability() -> None:
    input_events = [
        event(5),
        event(6),
        event(10),
        event(1440),
        replace(event(15), available_at=START + timedelta(days=2)),
        replace(event(18), kind="carbohydrate", unit="g"),
        replace(event(19), kind="bolus", observation_status="blank"),
    ]
    assert observation(input_events, START, 1) == {
        "possible_slots": 288,
        "observed_slots": 2,
        "largest_empty_run_minutes": 1425,
        "recorded_carbs": 1,
        "recorded_bolus": 0,
    }


def test_common_scoring_keeps_sparse_people_in_observation_denominator(tmp_path: Path) -> None:
    artifact = InferenceArtifact.model_validate(
        {
            "point_profiles": ["context-offset"] * 4,
            "frozen_profiles": ["v4"] * 4,
            "model_sha256": {"v4": "a" * 64},
            "constant_radii": [10] * 4,
            "normalized_quantile": None,
            "calibration_participants": 3,
        }
    )
    profile_path = tmp_path / "substituted-profile.json"
    profile_path.write_text(artifact.model_dump_json())
    with pytest.raises(ValueError, match="original pooled"):
        locked_profile(profile_path)
    rows = [row(h) for h in (*range(24), 168, 335, 336, 340)]
    sources = (SourceData((event(0), event(0, "sparse")), 0, "b" * 64),)
    points = np.full((len(rows), 4), 100.0)
    result = study(sources, rows, points, artifact)
    for period in result["periods_days"].values():
        assert period["source_participants_with_cgm"] == 2
        assert period["participants_with_matured_windows"] == 1
        assert period["common_scored_windows"] == 2
        assert period["fixed_offset"]["participants"] == 1
    assert result["locked_rolling_profile_on_common_windows"]["participants"] == 1


def test_paired_uncertainty_resamples_people_and_is_deterministic() -> None:
    pairs = [(np.full(4, 20.0), np.full(4, v)) for v in (19.0, 22.0, 16.0)]
    report = paired_summary(pairs)
    assert report == paired_summary(pairs)
    assert report["candidate_minus_frozen_mae"] == [-1.0] * 4
    assert report["participants_improved"] == [2] * 4
    assert len(report["paired_bootstrap_95_percentile"]) == 2
    assert paired_summary(pairs[:1])["paired_bootstrap_95_percentile"] is None
