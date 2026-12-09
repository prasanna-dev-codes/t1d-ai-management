"""In-process image estimation boundary for isolated synthetic fixtures."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

from .calculation import Portion
from .references import bounded


@dataclass(frozen=True)
class Estimate:
    grams: Decimal
    uncertainty_g: Decimal | None
    model_version: str
    prompt_version: str
    input_provenance: str

    def __post_init__(self) -> None:
        if not bounded(self.grams) or not all(
            part.strip()
            for part in (self.model_version, self.prompt_version, self.input_provenance)
        ):
            raise ValueError("Incomplete estimate")
        if self.uncertainty_g is not None:
            bounded(self.uncertainty_g)


class SyntheticEstimator(Protocol):
    def __call__(self, image: bytes, provenance: str) -> Estimate: ...


def estimate_fixture(
    image: bytes,
    provenance: str,
    provider: SyntheticEstimator | None = None,
    *,
    enabled: bool = False,
) -> Estimate | None:
    """Return no estimate unless a caller explicitly injects an isolated fixture provider."""
    if not enabled or provider is None:
        return None
    if not image or len(image) > 8 * 1024**2 or not provenance.startswith("synthetic:"):
        raise ValueError("Valid synthetic image provenance is required")
    result = provider(image, provenance)
    if result.input_provenance != provenance:
        raise ValueError("Estimate provenance mismatch")
    return result


@dataclass(frozen=True)
class PortionProposal:
    food_revision_id: UUID
    provider_id: str
    provider_version: str
    estimate: Estimate
    method: Literal["synthetic-image-fixture"] = "synthetic-image-fixture"

    def draft_portion(self, proposed_at: datetime) -> Portion:
        """Supply an estimated portion to preview only."""
        return Portion(
            self.estimate.grams, "g", "estimated", self.estimate.input_provenance, proposed_at
        )


@dataclass(frozen=True)
class PortionUnavailable:
    reason: Literal["feature_disabled", "provider_unavailable"]


def propose_fixture_portion(
    image: bytes,
    provenance: str,
    food_revision_id: UUID,
    provider: SyntheticEstimator | None = None,
    *,
    enabled: bool = False,
    provider_id: str,
    provider_version: str,
) -> PortionProposal | PortionUnavailable:
    """Bind a synthetic draft estimate to the food revision chosen for review."""
    if not enabled:
        return PortionUnavailable("feature_disabled")
    if provider is None:
        return PortionUnavailable("provider_unavailable")
    if not provider_id.strip() or not provider_version.strip():
        raise ValueError("Incomplete provider identity")
    estimate = estimate_fixture(image, provenance, provider, enabled=True)
    assert estimate is not None
    return PortionProposal(food_revision_id, provider_id, provider_version, estimate)
