"""In-process image estimation boundary for isolated synthetic fixtures."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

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
