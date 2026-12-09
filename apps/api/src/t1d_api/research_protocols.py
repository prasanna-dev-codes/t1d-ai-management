"""Non-numerical research availability based on committed synthetic evidence."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from t1d_memory.episodes import foods_and_nutrients

from t1d_api.context_capture import ContextualMetabolicInputs
from t1d_api.milestone_d.contracts import DeliveryInput
from t1d_api.synthetic_forecast.canonical import canonical_forecast_features
from t1d_api.synthetic_forecast.engine import Abstain

ProtocolKind = Literal["active_insulin", "meal_simulation", "correction_simulation", "combined"]


@dataclass(frozen=True)
class ProtocolAvailability:
    version: Literal["research-protocol-availability-v1"]
    protocol: ProtocolKind
    status: Literal["unavailable"]
    reason_codes: tuple[str, ...]
    glucose_revisions: tuple[UUID, ...]
    meal_revision: UUID | None


def assess_protocols(
    evidence: ContextualMetabolicInputs, *, confirmed_meal_revision: UUID | None = None
) -> tuple[ProtocolAvailability, ...]:
    """Report evidence gaps. A successful read never authorizes numerical use."""
    common = ["INDEPENDENT_PROTOCOL_APPROVAL_REQUIRED"]
    if not evidence.settings or any(
        setting.status != "available" for _, setting in evidence.settings
    ):
        common.append("REVIEWED_SETTINGS_UNAVAILABLE")
    if not evidence.actual_delivery or any(
        not isinstance(item.payload, DeliveryInput)
        or item.payload.quantity is None
        or item.reference.product_revision is None
        for item in evidence.actual_delivery
    ):
        common.append("ACTUAL_DELIVERY_EVIDENCE_INCOMPLETE")

    glucose: list[str] = []
    glucose_revisions: tuple[UUID, ...] = ()
    try:
        glucose_revisions = tuple(
            row.id for row in canonical_forecast_features(evidence.canonical).readings
        )
    except Abstain:
        glucose.append("GLUCOSE_RESEARCH_INPUT_UNAVAILABLE")

    weighed_meals = {revision for revision, observations in evidence.weighing if observations}
    meal_ready = any(
        row.id == confirmed_meal_revision
        and row.id in weighed_meals
        and row.kind == "meal"
        and row.quality != "quarantined"
        and row.data.get("status") == "confirmed"
        and foods_and_nutrients(row) is not None
        for row in evidence.canonical.events
    )
    meal = [] if meal_ready else ["CONFIRMED_WEIGHED_MEAL_EVIDENCE_UNAVAILABLE"]
    outcome = ["QUALIFIED_NUMERICAL_MODEL_AND_UNCERTAINTY_UNAVAILABLE"]

    def unavailable(protocol: ProtocolKind, reasons: list[str]) -> ProtocolAvailability:
        return ProtocolAvailability(
            "research-protocol-availability-v1",
            protocol,
            "unavailable",
            tuple(reasons),
            glucose_revisions if protocol != "active_insulin" else (),
            confirmed_meal_revision
            if meal_ready and protocol in {"meal_simulation", "combined"}
            else None,
        )

    return (
        unavailable("active_insulin", common + outcome),
        unavailable("meal_simulation", common + glucose + meal + outcome),
        unavailable("correction_simulation", common + glucose + outcome),
        unavailable("combined", common + glucose + meal + outcome),
    )
