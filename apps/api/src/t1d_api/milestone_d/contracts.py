"""Additive synthetic Milestone D transport contracts."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, JsonValue, model_validator

from t1d_api.data.schemas import ExplicitTime, Input, Nonnegative, Opaque, Positive

Text = Annotated[str, Field(min_length=1, max_length=256)]
Review = Literal["provisional", "approved", "withdrawn"]
RecordKind = Literal["product", "delivery", "profile", "context", "food", "reference"]


class RevisionInput(Input):
    identity: Opaque
    predecessor: UUID | None = None


class ProductInput(RevisionInput):
    brand: Text
    ingredient: Text
    formulation: Text
    market: Opaque
    presentation: Text
    label_evidence: Opaque
    concentration: Positive | None = None
    concentration_unit: Literal["U/mL"] | None = None
    review: Review
    available_from: ExplicitTime
    available_until: ExplicitTime | None = None

    @model_validator(mode="after")
    def reviewed_source(self) -> "ProductInput":
        if self.available_until is not None and self.available_until <= self.available_from:
            raise ValueError("Invalid product effective interval")
        if (self.concentration is None) != (self.concentration_unit is None):
            raise ValueError("Concentration requires explicit units")
        if self.review == "approved" and (
            not self.label_evidence.startswith("synthetic:") or self.market != "synthetic"
        ):
            raise ValueError("Only synthetic fixture product approvals are enabled")
        return self


class DeliveryInput(RevisionInput):
    event_kind: Literal[
        "planned", "reported_actual", "observed", "programmed_basal", "delivered_basal", "cancelled"
    ]
    product_revision: UUID
    event_time: ExplicitTime
    end_at: ExplicitTime | None = None
    quantity: Nonnegative | None = None
    unit: Literal["U", "U/hour"] | None = None
    missing_reason: Literal["not_reported", "unknown"] | None = None
    source: Opaque
    source_version: Opaque | None = Field(default=None, json_schema_extra={"x-omittable": True})
    plan_revision: UUID | None = None

    @model_validator(mode="after")
    def delivery_shape(self) -> "DeliveryInput":
        basal = self.event_kind in {"programmed_basal", "delivered_basal"}
        if (
            basal != (self.end_at is not None)
            or self.end_at is not None
            and self.end_at <= self.event_time
        ):
            raise ValueError("Basal requires a complete positive interval")
        if (self.quantity is None) != (self.missing_reason is not None):
            raise ValueError("Missing quantity requires a reason")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("Quantity requires a unit")
        if self.unit == "U/hour" and not basal:
            raise ValueError("Rate is valid only for basal")
        if self.event_kind == "cancelled":
            if self.plan_revision is None or self.quantity is not None:
                raise ValueError("Cancellation must target a plan without delivery")
        elif self.plan_revision is not None:
            raise ValueError("Unexpected plan reference")
        return self


class ProfileSetting(Input):
    name: Opaque
    value: Nonnegative
    unit: Opaque


class ProfileInput(RevisionInput):
    effective_from: ExplicitTime
    effective_until: ExplicitTime | None = None
    evidence: Opaque
    status: Literal["pending", "approved", "revoked"]
    settings: Annotated[list[ProfileSetting], Field(max_length=32)]
    unavailable_reason: Literal["approval_pending", "revoked"] | None = None

    @model_validator(mode="after")
    def profile_state(self) -> "ProfileInput":
        if self.effective_until is not None and self.effective_until <= self.effective_from:
            raise ValueError("Invalid effective interval")
        if len({value.name for value in self.settings}) != len(self.settings):
            raise ValueError("Duplicate profile parameter")
        expected = {"pending": "approval_pending", "approved": None, "revoked": "revoked"}
        if (
            self.unavailable_reason != expected[self.status]
            or self.status == "approved"
            and not self.settings
        ):
            raise ValueError("Incomplete profile state")
        return self


class ContextInput(RevisionInput):
    context_kind: Literal["activity", "sleep", "stress", "illness", "weight", "routine"]
    started_at: ExplicitTime
    ended_at: ExplicitTime | None = None
    completion: Literal["complete", "partial", "instant"]
    source: Opaque
    source_version: Opaque | None = Field(default=None, json_schema_extra={"x-omittable": True})
    value: Nonnegative | None = None
    unit_or_scale: Opaque | None = None
    source_recorded_at: ExplicitTime | None = None
    missing_reason: Literal["not_reported", "unknown"] | None = None

    @model_validator(mode="after")
    def bounded_context(self) -> "ContextInput":
        if (self.value is None) != (self.unit_or_scale is None):
            raise ValueError("Observation value requires its unit or named scale")
        if (self.completion == "complete") != (self.ended_at is not None):
            raise ValueError("Complete intervals require an end")
        if self.missing_reason is not None and self.value is not None:
            raise ValueError("Known context cannot also be unavailable")
        if self.source_recorded_at is not None and (
            self.source_recorded_at < (self.ended_at or self.started_at)
            or self.value is None
            and self.missing_reason is None
        ):
            raise ValueError("Context source clock or missingness is inconsistent")
        if self.ended_at is not None and self.ended_at <= self.started_at:
            raise ValueError("Invalid context interval")
        if self.context_kind in {"sleep", "activity"} and self.completion == "instant":
            raise ValueError("Activity and sleep require interval semantics")
        if self.context_kind == "weight" and (
            self.unit_or_scale != "kg" or self.value is None or self.value <= 0
        ):
            raise ValueError("Weight requires a positive value in kg")
        return self


class FoodInput(RevisionInput):
    name: Text
    aliases: Annotated[list[Text], Field(max_length=30)]
    locale: Opaque
    preparation: Text
    ingredient_scope: Text
    source: Opaque
    review: Review


class NutrientInput(Input):
    nutrient: Literal["carbohydrate_g", "protein_g", "fat_g", "energy_kcal", "sodium_mg"]
    value: Nonnegative | None
    missing: Literal["not_reported", "not_measured"] | None = None
    uncertainty: Nonnegative | None = None


class ReferenceInput(RevisionInput):
    food_revision: UUID
    publisher: Text
    release: Opaque
    item: Opaque
    source: Opaque
    usage_basis: Text
    preparation: Text
    basis_g: Positive
    nutrients: Annotated[list[NutrientInput], Field(max_length=5)]
    review: Review


class StoredRevision(Input):
    id: UUID
    kind: str
    identity: str
    revision: int
    supersedes_id: UUID | None
    actor_id: UUID
    recorded_at: ExplicitTime
    payload: dict[str, JsonValue]


class RevisionPage(Input):
    records: list[StoredRevision]
    truncated: bool


class ImportInput(Input):
    device: Opaque
    format_version: Literal["synthetic-cgm-offset-v1", "synthetic-libre-csv-v1"] = (
        "synthetic-cgm-offset-v1"
    )
    clock_zone: Opaque | None = None
    csv: Annotated[str, Field(min_length=1, max_length=64000)]


class ImportRow(Input):
    row: int
    status: Literal["accepted", "duplicate", "conflict", "quarantined"]
    reason: str | None
    original_clock: str
    original_recorded_clock: str | None = None
    category: Literal["historical_sensor", "scan_sensor"] | None = None
    normalized_mmol_l: str | None = None
    normalization_version: Literal["niddk-0.0555-v1"] | None = None


class ImportPreview(Input):
    id: UUID
    sha256: str
    rows: list[ImportRow]
    format_version: Literal["synthetic-cgm-offset-v1", "synthetic-libre-csv-v1"] = (
        "synthetic-cgm-offset-v1"
    )


class ImportCommit(Input):
    preview_id: UUID
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    accepted_rows: Annotated[list[int], Field(min_length=1, max_length=100)]


class ResearchExtensionReference(Input):
    kind: Literal["delivery", "context"]
    revision_id: UUID
    revision: int
    source_ref: Opaque
    source_version: Opaque
    product_revision: UUID | None
    classification: Literal["delivered", "insulin_intent", "patient_context"]


class CanonicalFeatureEvidence(Input):
    feature: str
    revision_id: UUID | None = None
    source_ref: str | None = None
    source_version: str | None = None
    event_at: ExplicitTime | None = None
    end_at: ExplicitTime | None = None
    source_recorded_at: ExplicitTime | None = None
    ledger_recorded_at: ExplicitTime | None = None
    available_at: ExplicitTime | None = None
    original_unit: str | None = None
    normalized_unit: str | None = None
    value: str | None = None
    quality: Literal["accepted", "warning", "quarantined"] | None = None
    status: Literal[
        "eligible", "missing", "unavailable", "quarantined", "unsupported", "not_applicable"
    ]
    reason: str | None = None
    method: str | None = None
    uncertainty: Literal["unqualified", "reported", "not_applicable"] = "unqualified"
    dependencies: list[UUID] = Field(default_factory=list)
    reviewer_id: UUID | None = None
    approval_evidence: str | None = None


class CanonicalEligibility(Input):
    version: Literal["canonical-research-eligibility-v1"] = "canonical-research-eligibility-v1"
    capture_sha256: str
    committed_view_at: ExplicitTime
    items: list[CanonicalFeatureEvidence]


class ResearchProtocolEvidence(Input):
    version: Literal["research-protocol-evidence-v1"] = "research-protocol-evidence-v1"
    protocol: Literal["active_insulin", "meal_simulation", "correction_simulation", "combined"]
    status: Literal["unavailable"] = "unavailable"
    uncertainty: Literal["unqualified"] = "unqualified"
    setting_evidence: Literal["unbound"] = "unbound"
    setting_limitation: Literal["approved_protocol_setting_requirements_unavailable"] = (
        "approved_protocol_setting_requirements_unavailable"
    )
    feature_evidence_sha256: str | None = Field(
        default=None, json_schema_extra={"x-omittable": True}
    )
    nutrient_evidence: Literal["historical-confirmation-provenance"] = (
        "historical-confirmation-provenance"
    )
    capture_sha256: str
    audit_correlation_id: UUID
    meal_revision: UUID | None
    food_revisions: list[UUID]
    nutrient_revisions: list[UUID]
    cgm_revisions: list[UUID]
    delivery_revisions: list[UUID]
    product_revisions: list[UUID]
    reason_codes: list[str]


class ResearchEvidenceReport(Input):
    scope: Literal["disposable-synthetic-research"] = "disposable-synthetic-research"
    id: UUID
    from_time: ExplicitTime
    through_time: ExplicitTime
    observed_cgm_count: int
    confirmed_meal_count: int
    weighed_meal_count: int
    actual_delivery_count: int
    insulin_intent_count: int
    context_count: int
    canonical_sha256: str
    evidence_revision_ids: list[UUID]
    extension_evidence: list[ResearchExtensionReference] = Field(
        default_factory=list, json_schema_extra={"x-omittable": True}
    )
    protocol_unavailable: dict[str, list[str]]
    protocol_evidence: list[ResearchProtocolEvidence] = Field(
        default_factory=list, json_schema_extra={"x-omittable": True}
    )
    feature_eligibility: CanonicalEligibility | None = Field(
        default=None, json_schema_extra={"x-omittable": True}
    )
    personalization_readiness: Literal["criteria_pending"] = "criteria_pending"
    limitations: list[str]


class PortionReviewRequest(Input):
    food_revision: UUID


class PortionReviewResult(Input):
    food_revision: UUID
    status: Literal["proposed", "disabled", "unavailable", "failed"]
    estimated_grams: str | None = None
    uncertainty_grams: str | None = None
    provider: Literal["synthetic-fixture"] | None = None
    version: Literal["v1"] | None = None


class MeasuredComponent(Input):
    food_revision: UUID
    reference_revision: UUID
    grams: Positive
    measured_at: ExplicitTime
    source: Opaque


class MeasuredMeal(Input):
    identity: Opaque
    revision: int = Field(default=1, ge=1, le=1_000_000)
    predecessor: UUID | None = None
    event_time: ExplicitTime
    recorded_at: ExplicitTime
    correction_reason: Opaque | None = None
    components: Annotated[list[MeasuredComponent], Field(min_length=1, max_length=50)]
    reviewed: bool = False
    record_measurement_provenance: bool = Field(
        default=False, json_schema_extra={"x-omittable": True}
    )

    @model_validator(mode="after")
    def correction(self) -> "MeasuredMeal":
        if (self.revision == 1) != (self.predecessor is None and self.correction_reason is None):
            raise ValueError("Correction requires expected predecessor and reason")
        if self.revision > 1 and (self.predecessor is None or self.correction_reason is None):
            raise ValueError("Incomplete correction")
        return self


class MealCalculation(Input):
    version: str
    components: list[list[dict[str, JsonValue]]]
    totals: list[dict[str, JsonValue]]
    complete: bool
    fpu: Literal["unavailable"] = "unavailable"


class SettingResolution(Input):
    status: Literal["available", "unavailable"]
    reason: (
        Literal[
            "missing",
            "overlap",
            "revoked",
            "pending_review",
            "unverified_historical_visibility",
            "history_limit",
        ]
        | None
    )
    revision_id: UUID | None = None
    value: Nonnegative | None = None
    unit: Opaque | None = None
    effective_from: ExplicitTime | None = Field(default=None, exclude_if=lambda v: v is None)
    effective_until: ExplicitTime | None = Field(default=None, exclude_if=lambda v: v is None)
    reviewer_id: UUID | None = Field(default=None, exclude_if=lambda v: v is None)
    approval_evidence: Opaque | None = Field(default=None, exclude_if=lambda v: v is None)
    ledger_recorded_at: ExplicitTime | None = Field(default=None, exclude_if=lambda v: v is None)
