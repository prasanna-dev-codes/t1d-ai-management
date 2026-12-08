# Milestone D joint contract review matrix

This is a candidate for joint adoption. The recorded backend positions in [Archit's review](milestone-d-archit-contract-review.md) align with the following design principles. Prasanna and the owner still need to approve concrete wire schemas, privileges, retention, fixture provenance and migration order. Adopted D01–D05 remain authoritative. The examples are fictional and describe data, never therapy instructions.

## Shared envelope and invariants

Every canonical event has scoped ID, kind, schema and source mapping version, source chain identity, revision, predecessor or explicit first revision, event time or validated interval, original time evidence, source recording, optional receipt, server ingestion/availability and protected audit reference. Strict replay additionally pins committed evidence IDs and versions. Apply current consent and role before access. Preserve V1 reason and field shapes. Use bounded Decimal for recorded measurements and references. Null requires a typed reason where the omission is meaningful. Missing, zero, not applicable, quarantined and withdrawn are distinct. Revisions append atomically with audit/outbox. Concurrent stale predecessor returns 409. Retry identity is scoped by study, patient, actor, operation and idempotency key.

## Food, nutrition and meal records — Prasanna lead

- **Food identity and ingredient-sensitive distinction.** Stable food ID, immutable revision, locale/alias, recipe scope and approved references. Ingredients and allergens require separate sourced observations; ambiguity remains reviewable. Example: a shared alias has two candidate identities. Confirmation pins the reviewed revision or marks identity unavailable.
- **Measured portion.** Decimal mass with explicit unit, method, source, uncertainty and measurement time. Distinguish weighed and estimated amounts. Example: 125 g is measured, while an uncalibrated household volume has no implied mass.
- **Nutrition reference.** Publisher, release/item, rights and source evidence, preparation, basis, units, review, effective availability and amendment history. Example: a published entry specifies nutrient amounts per 100 g. Withdrawal blocks new use and retains historical provenance under current policy.
- **Nutrient uncertainty.** Versioned computation, exact reference IDs, mass basis, units, rounding policy, per-field estimate/uncertainty and reason for unavailable data. Never infer missing nutrition from classifier confidence. Example: unknown sodium remains unavailable even when energy is known.
- **Confirmed meal components.** Human review pins food, portion and reference revisions, computed totals and confirmation actor/time, independently of capture/consumption. V1 requires complete supported totals. Example: reviewed components sum to the meal total only after validation.
- **Meal revisions.** Expected predecessor, correction reason and revised component references. Intake time remains explicit. Example: revision 2 changes measured mass, and a competing correction against revision 1 conflicts after revision 2 commits.

## Canonical records — Archit proposed lead, Prasanna reviewing shared contracts

- **CGM import file.** Protected asset digest, product/market, schema/locale, mapping, provenance, rights, preview identity, atomic commit state and row outcome counts. Example: an Abbott export with an ambiguous local hour goes to preview quarantine with no canonical write.
- **CGM reading and clocks.** Source category, cadence, raw device clock/zone evidence, measured and recorded times, original glucose value and unit, normalization version or explicit unavailable reason. Example: an older reading uploaded today displays earlier measured time, present receipt time and the intervening gap.
- **Duplicate import.** Per-file digest and row identity; preserve source and provenance on exact repeats and quarantine conflicting observations until explicit correction. Example: two overlapping files produce one canonical copy of identical rows.
- **Insulin product and concentration.** Market, brand, ingredient, formulation, concentration with explicit units, presentation, source label, verification and revision. Example: a new pen links later entries to the new product revision.
- **Planned and actual delivery.** Distinct planned, self-reported or device-observed delivery, programmed basal and delivered interval fields; observed quantity/unit or unknown. Example: a planned entry has no recorded exposure.
- **Correction or cancellation.** Append to the referenced event chain; record reason, actor, provenance and delivery-state evidence. Cancel a plan explicitly; never infer a delivered amount. Example: cancelling a plan does not produce a zero-quantity actual record.
- **Clinical settings.** Versioned values and patient scope, explicit units, effective interval, reviewer, independent approval and revocation events, knowledge time and explicit unavailable states. Example: an overlapping or pending profile is withheld until reviewed. No default values.
- **Activity, sleep and context.** Versioned type, source, provenance, value/scale/unit where applicable, interval completion and raw clock evidence. Example: a missing sleep end is partial; unknown stress is distinct from a reported zero on a named scale.

## Experimental envelopes — shared review, Archit leads metabolic engineering

- **Forecast.** Versioned profile, horizon/units, input snapshot, artifact, uncertainty and eligibility reasons, current access and approval. Example: unsupported cadence returns an abstention with no estimate.
- **Research simulation.** Separate versioned protocol, authorized exposure inputs, immutable snapshot, uncertainty and trace, or unavailable with reasons. Meal-only, correction-only and combined scenarios require qualified independent review and separate approval; no treatment or actuation fields. Example: unapproved protocol is unavailable.
- **Errors and abstention.** Scoped redacted envelope with normalized reason, correlation and retry classification. Use conflict for stale predecessor, valid abstention for insufficient eligible evidence, unavailable for dependency or approved-version failures. Error or abstention never silently selects another profile.

## Outstanding joint decisions

Approve per-operation schemas and reason codes, precise field nullability and rounding, food/ref identifier authority, approved data/rights, historical import format, retention and erasure, and visibility of projections. Archit agreed to reserve 0004 after 0003 for snapshots. Review 0004 before reserving subsequent revisions, and allocate a shared single-head sequence before either developer adds a migration. The third member retains existing responsibilities.
