# Architecture V2

Adopted planning baseline extending the [five-tier modular monolith](architecture.md). PostgreSQL remains authoritative; TimescaleDB handles time-series layout and pgvector/Neo4j remain rebuildable derived indexes. Existing ADRs remain in force pending review.

1. **Vision-to-Nutrition Intelligence.** Ephemeral image analysis returns versioned candidates for human review. Phase 04 links explicit measured/estimated portions and reference revisions to confirmed meals. Image time and consumed meal time travel separately.
2. **Personalized Metabolic Memory.** Derive patient-scoped episodes from confirmed meals, eligible completed context and CGM. Scope before retrieval and recheck canonical revisions, consent and cutoff before releasing cached or ranked evidence. Rebuild or invalidate stale projections via outbox metadata.
3. **Glucose Forecasting and Personalization.** Separate vendor normalization and immutable feature snapshots from model inference. Serve only approved profile/cadence combinations. Evaluate CGM-only and optional context/adaptation profiles separately. Pin model, feature profile, calibration, source and cutoff. Keep offline experiments isolated from serving.
4. **Safety and Clinical Research Simulation.** Apply deterministic gates at entry and output, including retry/cache paths. Separate input rejection, valid abstention and dependency failure. Keep simulation as a separately authorized research boundary with scoped storage and audit. Forecasts have no setting-write or actuation path.
5. **Human-in-the-Loop Application.** Web onboarding, import preview, historical injection/context recording, meal correction and researcher review all use scoped API contracts. Show units, revision history, uncertainty, missingness and review status. Clinician profile approval uses its own authorization.

Proposed flow is source adapter or human UI → scoped API → canonical revision plus audit/outbox → cutoff-bound snapshot → eligible retrieval/forecast → final gate and research display. The canonical import path must accept a vendor export only through an approved mapping. Absent sensor data, late corrections and policy revocation remain explicit throughout.

Open ADR decisions are additive versioning and catalogue identifiers, effective/knowledge-time profile rules, workstream package placement under the monolith, derived index invalidation and outage semantics, external adapter format and governance, and simulation isolation with default-deny access. Review thresholds, algorithm choices, deployment settings and permissions separately. [Shared contracts](shared-contracts-v2.md)

## First integration boundary

Retain Archit's `phases/phase-05-memory` placement with existing API service wiring for the first slice. Reuse Phase 02 ingestion, current authorization, meal confirmation and event revisions, and retain ADR-007 vision. Canonical PostgreSQL revision transactions write protected audit and outbox references. The Phase 05 memory service, owned by Archit, is accountable for one revision-aware projection reconciliation path: consume or reconcile canonical outbox/revision changes, tombstone invalid episode manifests and rebuild pgvector and Neo4j projections idempotently. Reads recheck canonical evidence and current access even while invalidation is pending.

PostgreSQL or required audit failure withholds results. Neo4j outage yields explicit unavailable/abstention unless an approved retrieval profile allows a tested structured-only mode with a visible degraded status. Rebuild and projection status are auditable. No projection can restore a superseded or revoked canonical fact. [Decision register](decisions/v2-decision-register.md)

[Owner adoption, 2026-12-07](decisions/v2-owner-adoption-2026-12-07.md)
