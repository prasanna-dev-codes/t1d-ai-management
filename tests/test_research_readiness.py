from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.research_readiness import assess_readiness
from t1d_memory.contracts import Event

CUTOFF = datetime(2020, 1, 15, tzinfo=UTC)


def test_seven_day_factors_count_distinct_readings_and_exclude_conflicts() -> None:
    def cgm(days: int, value: str, identity: int) -> Event:
        when = CUTOFF - timedelta(days=days)
        return Event(
            id=UUID(int=identity),
            study_id=UUID(int=10),
            patient_id=UUID(int=11),
            kind="cgm",
            event_time=when,
            available_at=when,
            revision=1,
            source_chain=f"synthetic:{identity}",
            quality="accepted",
            data={"glucose_mmol_l": Decimal(value), "sensor_status": "valid"},
        )

    first = cgm(7, "5.5", 1)
    rows = (
        first,
        cgm(7, "5.50", 2),
        cgm(6, "5.6", 3),
        cgm(6, "5.7", 4),
        cgm(1, "6.0", 5),
        cgm(-1, "6.1", 6),
        cgm(8, "6.2", 7),
        cgm(0, "6.1", 8).model_copy(update={"available_at": CUTOFF + timedelta(seconds=1)}),
        cgm(2, "6.2", 9).model_copy(update={"quality": "quarantined"}),
        first.model_copy(
            update={"id": uuid4(), "kind": "insulin", "data": {"event_kind": "planned"}}
        ),
    )
    result = assess_readiness(MetabolicInputs(CUTOFF, rows))
    assert result.valid_cgm_instants == 2
    assert result.conflicting_cgm_instants == 1
    assert result.observed_span_seconds == timedelta(days=6).total_seconds()
    assert result.maximum_observation_gap_seconds == result.observed_span_seconds
    assert result.evidence_revision_ids == tuple(UUID(int=i) for i in (1, 2, 5))
    assert result.legacy_reported_delivery_records == 0
    assert "LEGACY_REPORTED_DELIVERY_NOT_OBSERVED" in result.limitations
    assert result.state == "criteria_pending"


def test_missing_observations_remain_unavailable() -> None:
    result = assess_readiness(MetabolicInputs(CUTOFF, ()))
    assert result.observed_span_seconds is None
    assert result.maximum_observation_gap_seconds is None
    assert "NO_USABLE_CGM" in result.limitations
    assert result.state == "criteria_pending"
