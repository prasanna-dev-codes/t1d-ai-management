from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest
from audit_personalized_forecasts import audit
from t1d_forecasting.offline_inference import forecast_payload
from t1d_forecasting.windows import Window


def window(person: str, target: float) -> Window:
    start = datetime(2020, 1, 1)
    return Window(
        "synthetic",
        person,
        "fixture",
        start,
        start,
        start + timedelta(hours=2),
        (),
        (target,) * 4,
        "fixture",
    )


def test_overflowing_interval_never_produces_an_eligible_payload() -> None:
    points = np.full((1, 4), 100.0)
    radii = np.zeros((1, 4))
    points[0, 2], radii[0, 2] = 1.7e308, 5e307
    with pytest.raises(ValueError, match="Invalid forecast computation"):
        forecast_payload(points, radii)


def test_unsigned_lower_bound_does_not_wrap_above_zero() -> None:
    points = np.asarray([[100, 100, 100, 3]], dtype=np.uint8)
    payload = forecast_payload(points, np.full_like(points, 5))
    assert payload["status"] == "abstained" and payload["points"] == []


def test_valid_integer_upper_bound_is_calculated_without_wraparound() -> None:
    payload = forecast_payload(
        np.full((1, 4), 240, dtype=np.uint8), np.full((1, 4), 30, dtype=np.uint8)
    )
    assert [p["upper_mg_dl"] for p in payload["points"]] == [270.0] * 4


def test_issued_coverage_is_person_balanced_and_withheld_forecasts_stay_counted() -> None:
    rows = [window("a", 90), window("a", 110), window("b", 180), window("c", 100)]
    points = np.full((4, 4), 100.0)
    points[-1, -1] = 10  # At a single horizon the lower limit is exactly zero.
    result = audit(rows, points, np.full(4, 10.0))
    assert result["issued"] == 3 and result["withheld"] == 1
    assert result["participants_with_input"] == 3
    assert result["participants_with_issued_forecasts"] == 2
    assert result["issued_participant_mean_coverage"] == [0.5] * 4
    assert result["withheld_by_reason"] == {"INTERVAL_OUTSIDE_POSITIVE_DOMAIN": 1}
    changed = [replace(r, targets=(200.0,) * 4) for r in rows]
    again = audit(changed, points, np.full(4, 10.0))
    assert again["issued"] == result["issued"]
    assert again["issued_participant_mean_coverage"] == [0.0] * 4


def test_empty_issued_set_reports_unavailable_coverage() -> None:
    result = audit([window("a", 100)], np.full((1, 4), 5.0), np.full(4, 6.0))
    assert result["issued"] == 0 and result["withheld"] == 1
    assert result["issued_participant_mean_coverage"] is None


def test_observed_range_counts_preserve_abstentions_and_exact_boundaries() -> None:
    rows = [window("a", value) for value in (69, 70, 180, 181, 61)]
    points = np.repeat(np.asarray([[68], [69], [182], [180], [1]]), 4, axis=1)
    result = audit(rows, points, np.full(4, 5.0))["retrospective_point_range_counts"]
    assert result["below_70"] == {
        "observed": [2] * 4,
        "withheld_observed": [1] * 4,
        "issued_true_positive": [1] * 4,
        "issued_false_positive": [1] * 4,
        "issued_false_negative": [0] * 4,
    }
    assert result["above_180"]["issued_false_negative"] == [1] * 4
    assert result["above_180"]["issued_false_positive"] == [1] * 4
    with pytest.raises(ValueError, match="observed outcomes"):
        audit([window("bad", float("nan"))], points[:1], np.full(4, 5.0))


def test_missing_horizon_widths_are_not_silently_broadcast() -> None:
    with pytest.raises(ValueError, match="four interval radii"):
        audit([window("a", 100)], np.full((1, 4), 100.0), np.asarray([[5.0]]))
