"""Map committed canonical CGM into the original synthetic preprocessing engine."""

from decimal import Decimal

from t1d_memory.contracts import Event

from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.synthetic_forecast.contracts import Reading
from t1d_api.synthetic_forecast.engine import Abstain, Snapshot, snapshot


def canonical_reading(event: Event) -> Reading:
    unit = event.data.get("glucose_unit")
    value = event.data.get("glucose_value")
    flags = event.data.get("quality_flags")
    if (
        event.kind != "cgm"
        or unit not in ("mg/dL", "mmol/L")
        or (value is not None and not isinstance(value, Decimal))
        or not isinstance(flags, tuple)
        or any(not isinstance(flag, str) for flag in flags)
    ):
        raise Abstain("INVALID_CANONICAL_CGM")
    return Reading(
        id=event.id,
        event_time=event.event_time,
        available_at=event.available_at,
        value=float(value) if value is not None else None,
        unit="mg/dL" if unit == "mg/dL" else "mmol/L",
        quality=event.quality,
        valid_sensor=event.data.get("sensor_status") == "valid",
        quality_flags=flags,
    )


def canonical_forecast_features(inputs: MetabolicInputs) -> Snapshot:
    """Use fresh capture only. This does not expose, persist or authorize a forecast."""
    return snapshot(
        [canonical_reading(event) for event in inputs.events if event.kind == "cgm"],
        inputs.cutoff,
    )
