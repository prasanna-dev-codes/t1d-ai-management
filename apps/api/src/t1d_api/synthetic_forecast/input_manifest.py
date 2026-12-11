"""Internal synthetic forecast evidence format awaiting protected storage approval."""

from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator
from t1d_memory.episodes import canonical_hash

from t1d_api.db.session import Scope
from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.synthetic_forecast.canonical import canonical_forecast_features
from t1d_api.synthetic_forecast.contracts import (
    ForecastContract,
    ForecastPoint,
    ForecastRequest,
    Horizon,
    Profile,
    Reading,
    Time,
)
from t1d_api.synthetic_forecast.engine import Abstain, Snapshot, load_bundle, predict, snapshot

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ForecastInputManifest(ForecastContract):
    version: Literal["synthetic-forecast-input-v1"] = "synthetic-forecast-input-v1"
    operation: Literal["synthetic-cgm-forecast"] = "synthetic-cgm-forecast"
    capture_boundary: Literal["fresh-committed-view"] = "fresh-committed-view"
    feature_version: Literal["cgm12-five-minute-age-aware-v1"] = "cgm12-five-minute-age-aware-v1"
    preprocessing_version: Literal["synthetic-research-grid5-fresh5-v2"] = (
        "synthetic-research-grid5-fresh5-v2"
    )
    uncertainty_method: Literal["synthetic-patient-max-split-residual-v1"] = (
        "synthetic-patient-max-split-residual-v1"
    )
    cadence_minutes: Literal[5] = 5
    id: UUID
    study_id: UUID
    patient_id: UUID
    actor_id: UUID
    audit_reference: UUID
    result_id: UUID
    cutoff: Time
    expires_at: Time
    retention_policy_ref: Annotated[str, Field(min_length=1, max_length=128)]
    canonical_inputs_sha256: Digest
    feature_inputs_sha256: Digest
    artifact_sha256: Digest
    model_version_id: UUID
    model_profile: Profile
    horizons_minutes: Annotated[tuple[Horizon, ...], Field(min_length=1, max_length=4)]
    readings: Annotated[tuple[Reading, ...], Field(min_length=12, max_length=12)]
    result_sha256: Digest

    @model_validator(mode="after")
    def validate_boundaries(self) -> "ForecastInputManifest":
        if self.expires_at <= self.cutoff:
            raise ValueError("Expiry must follow capture")
        if len(set(self.horizons_minutes)) != len(self.horizons_minutes):
            raise ValueError("Forecast horizons must be unique")
        if len({reading.id for reading in self.readings}) != len(self.readings):
            raise ValueError("Source revisions must be unique")
        if any(
            reading.event_time > self.cutoff or reading.available_at > self.cutoff
            for reading in self.readings
        ):
            raise ValueError("Forecast source falls outside the capture boundary")
        return self

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


def forecast_output_digest(points: list[ForecastPoint]) -> str:
    return canonical_hash([point.model_dump(mode="json") for point in points])


def prepare_manifest(
    scope: Scope,
    inputs: MetabolicInputs,
    request: ForecastRequest,
    *,
    retention_policy_ref: str,
    retention: timedelta,
    audit_reference: UUID,
) -> ForecastInputManifest:
    """Prepare evidence only. Persistence and authorized release are separate."""
    if request.input_cutoff != inputs.cutoff:
        raise Abstain("UNVERIFIED_HISTORICAL_VISIBILITY")
    if any(
        (event.study_id, event.patient_id) != (scope.study_id, scope.patient_id)
        for event in inputs.events
    ):
        raise Abstain("FORECAST_INPUT_SCOPE_MISMATCH")
    state = canonical_forecast_features(inputs)
    bundle, artifact_sha256, model_id = load_bundle()
    model = next(model for model in bundle.models if model.profile == request.model_profile)
    return ForecastInputManifest(
        id=uuid4(),
        study_id=scope.study_id,
        patient_id=scope.patient_id,
        actor_id=scope.actor_id,
        audit_reference=audit_reference,
        result_id=uuid4(),
        cutoff=inputs.cutoff,
        expires_at=inputs.cutoff + retention,
        retention_policy_ref=retention_policy_ref,
        canonical_inputs_sha256=inputs.digest(),
        feature_inputs_sha256=state.sha256,
        artifact_sha256=artifact_sha256,
        model_version_id=model_id,
        model_profile=model.profile,
        horizons_minutes=request.horizons_minutes,
        readings=state.readings,
        result_sha256=forecast_output_digest(predict(state, model, request.horizons_minutes)),
    )


def reproduce_forecast(manifest: ForecastInputManifest, trusted_digest: str) -> list[ForecastPoint]:
    """Reproduce verified evidence. The caller must enforce current release eligibility."""
    if manifest.digest() != trusted_digest:
        raise Abstain("FORECAST_MANIFEST_INTEGRITY_FAILURE")
    bundle, artifact_sha256, model_id = load_bundle()
    if (artifact_sha256, model_id) != (manifest.artifact_sha256, manifest.model_version_id):
        raise Abstain("FORECAST_ARTIFACT_MISMATCH")
    state: Snapshot = snapshot(list(manifest.readings), manifest.cutoff)
    if state.sha256 != manifest.feature_inputs_sha256:
        raise Abstain("FORECAST_FEATURE_MISMATCH")
    model = next(model for model in bundle.models if model.profile == manifest.model_profile)
    points = predict(state, model, manifest.horizons_minutes)
    if forecast_output_digest(points) != manifest.result_sha256:
        raise Abstain("FORECAST_RESULT_MISMATCH")
    return points
