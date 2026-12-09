"""Authored outcome fixtures test the metrics without claiming prospective capture."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from t1d_api.synthetic_forecast.contracts import HORIZONS, ForecastPoint
from t1d_api.synthetic_forecast.outcomes import OutcomeObservation, OutcomeSlot, score_pair


@pytest.mark.parametrize(
    ("candidate_value", "missing", "coverage", "expected"),
    [
        (120.0, False, True, ()),
        (80.0, False, True, ("CANDIDATE_DOES_NOT_BEAT_BASELINE",)),
        (120.0, True, True, ("OUTCOME_MATCHES_INCOMPLETE",)),
        (119.0, False, False, ("CANDIDATE_INTERVAL_COVERAGE_INSUFFICIENT",)),
    ],
)
def test_score_uses_frozen_targets_and_observed_values(
    candidate_value: float, missing: bool, coverage: bool, expected: tuple[str, ...]
) -> None:
    cutoff = datetime(2026, 1, 1, tzinfo=UTC)
    baseline, candidate, slots = [], [], []
    for index, horizon in enumerate(HORIZONS):
        target = cutoff + timedelta(minutes=horizon)
        baseline.append(
            ForecastPoint(
                horizon_minutes=horizon,
                target_time=target,
                glucose_mg_dl=110,
                lower_mg_dl=90,
                upper_mg_dl=130,
            )
        )
        candidate.append(
            ForecastPoint(
                horizon_minutes=horizon,
                target_time=target,
                glucose_mg_dl=candidate_value,
                lower_mg_dl=candidate_value - 1,
                upper_mg_dl=130 if coverage else candidate_value,
            )
        )
        outcome = (
            None
            if missing and index == 0
            else OutcomeObservation(
                revision_id=UUID(int=index + 1),
                predecessor_id=None,
                revision=1,
                source_ref="synthetic:authored",
                source_version="1",
                measured_at=target,
                recorded_at=target,
                available_at=target,
                original_unit="mg/dL",
                normalized_value=120,
                quality="accepted",
            )
        )
        slots.append(
            OutcomeSlot(
                horizon_minutes=horizon,
                target_at=target,
                effective_lead_seconds=horizon * 60 - 40,
                outcome=outcome,
                reason="missing" if outcome is None else None,
            )
        )
    base, proposed, reasons = score_pair(baseline, candidate, tuple(slots))
    assert base is not None and proposed is not None
    assert base.mae_mg_dl == 10
    assert proposed.bias_mg_dl == candidate_value - 120
    assert reasons == expected
    shifted = candidate[:1] + [
        point.model_copy(update={"target_time": point.target_time + timedelta(seconds=1)})
        for point in candidate[1:]
    ]
    with pytest.raises(ValueError, match="target times"):
        score_pair(baseline, shifted, tuple(slots))
