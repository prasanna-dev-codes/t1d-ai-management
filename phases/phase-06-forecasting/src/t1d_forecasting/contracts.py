"""Strict frozen forecast, observation and portable model contracts."""

from datetime import datetime
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def explicit_time(value: object) -> str | datetime:
    if not isinstance(value, (str, datetime)) or (
        isinstance(value, str) and "t" not in value.lower()
    ):
        raise ValueError("Explicit zoned timestamp required")
    return value


Time = Annotated[AwareDatetime, BeforeValidator(explicit_time)]
Finite = Annotated[float, Field(allow_inf_nan=False)]
Horizon = Literal[30, 60, 90, 120]
Profile = Literal["persistence-v1", "linear-v1", "ridge-v1"]
HORIZONS: tuple[Horizon, ...] = (30, 60, 90, 120)
FEATURE_VERSION: Final = "cgm12-five-minute-age-aware-v1"
POLICY_VERSION: Final = "synthetic-research-grid5-fresh5-v2"


class ForecastContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Reading(ForecastContract):
    id: UUID
    event_time: Time
    available_at: Time
    value: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None
    unit: Literal["mg/dL", "mmol/L"]
    quality: Literal["accepted", "warning", "quarantined"]
    valid_sensor: bool
    quality_flags: tuple[str, ...] = ()


class ForecastPoint(ForecastContract):
    horizon_minutes: Horizon
    target_time: Time
    glucose_mg_dl: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    lower_mg_dl: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    upper_mg_dl: Annotated[float, Field(gt=0, allow_inf_nan=False)]

    @model_validator(mode="after")
    def ordered(self) -> "ForecastPoint":
        if not self.lower_mg_dl <= self.glucose_mg_dl <= self.upper_mg_dl:
            raise ValueError("Ordered interval required")
        return self
