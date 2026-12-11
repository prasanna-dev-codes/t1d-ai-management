# V2 decision register

The owner approved these design decisions on 2026-12-07. Implementation dependencies remain open. See the [dated adoption record](v2-owner-adoption-2026-12-07.md). Historical ADRs and V1 contracts remain preserved.

## D01 — Temporal integrity and reproducibility

- **Problem:** A pre-commit stamp or source event time can overstate historical availability.
- **Selected design:** Preserve Phase 02 stamps and pin committed snapshots, source evidence, cutoff and current authorization. Select known revision before event/quality filtering.
- **Alternatives considered:** Event-time-only replay and treating acceptance time as commit visibility.
- **Rationale:** Explicit snapshot membership preserves causality and supports repeatable results.
- **Implications and acceptance:** Distinguish device/recording/receipt/ingest/availability clocks. Test delayed sync, commit race, DST ambiguity, late correction, quarantine and revocation.
- **Remaining dependencies:** Approve snapshot persistence, query isolation and retention; define behavior when original committed evidence is absent.
- **Approval status:** Approved as design on 2026-12-07; implementation approval remains separate.

## D02 — Insulin history and profiles

- **Problem:** V1 amount/type requirements and generic corrected records cannot express all source and delivery states safely.
- **Selected design:** Typed actual/observed/plan/cancel/basal history, immutable corrections, pinned catalogue, effective/server-known settings and separate unavailable-capable investigational IOB.
- **Alternatives considered:** Extend V1 with sentinel values or treat programmed delivery as observed.
- **Rationale:** Recorded exposure, planned settings and derived estimates need distinct provenance and eligibility.
- **Implications and acceptance:** Test unknown vs zero, U vs U/hour, legacy correction visibility, pending/late/revoked profiles and unavailable IOB with missing inputs.
- **Remaining dependencies:** Approve vocabularies, regional catalogue evidence and qualified protocol/parameter review where applicable.
- **Approval status:** Approved as design on 2026-12-07; implementation approval remains separate.

## D03 — API compatibility

- **Problem:** A parallel route hierarchy could duplicate authorization and lose existing clients' semantics.
- **Selected design:** Keep V1 path/study scope and reuse existing data, meal, vision, memory and forecast contracts. Introduce a new version for incompatible meaning or shape.
- **Alternatives considered:** Replace V1 wholesale or overload fields to carry new meanings.
- **Rationale:** Preserve current callers and a single canonical write and access path.
- **Implications and acceptance:** Apply the per-operation map in [shared contracts](../shared-contracts-v2.md). Verify generated schemas, known reason codes, retry and revision compatibility with V1 fixtures.
- **Remaining dependencies:** Approve concrete V2 request/result schemas and reason registry on a per-operation basis.
- **Approval status:** Approved as design on 2026-12-07; implementation approval remains separate.

## D04 — Packages, migration and projections

- **Problem:** Package moves or parallel invalidators raise integration and migration risk.
- **Selected design:** Retain Archit's placement for the first slice, review 0002 → 0003 and assign Archit one reconciliation path over canonical revisions/outbox.
- **Alternatives considered:** Relocate packages first or treat vector/graph state as an independent authority.
- **Rationale:** A narrow slice preserves provenance and gives canonical checks a single owner.
- **Implications and acceptance:** Prove real-store upgrade, recovery, permissions, stale projection handling, graph outage and required audit withholding.
- **Remaining dependencies:** Approve isolated candidate, recovery copy, exact migration and derived profile policy.
- **Approval status:** Approved as design on 2026-12-07; implementation approval remains separate.

## D05 — Independent release gates

- **Problem:** Broad Phase 02 and advanced capability prerequisites could block basic food and capture work.
- **Selected design:** Phase 03 on the delivered baseline, separately authorized manual Phase 04, basic Phase 09 capture on stable scoped contracts, distinct release gates for each advanced capability.
- **Alternatives considered:** Whole-phase serial delivery or automatic release based on branch presence.
- **Rationale:** Each capability can be reviewed against its own evidence with an explicit scope decision.
- **Implications and acceptance:** Verify gate traceability in [Roadmap V2](../roadmap-v2.md) and keep simulation disabled pending independent clinical protocol review.
- **Remaining dependencies:** Owner phase approvals, food dataset/model rights, measured references, and clinical/governance review.
- **Approval status:** Approved as design on 2026-12-07; implementation approval remains separate.

## Synthetic forecast retention and migration — owner approved

The owner approved `synthetic-forecast-retention-v1` for disposable synthetic
research. PostgreSQL capture starts a 24-hour expiry shared by manifest
and reproducible result. Current scoped consent and exact source approval
are required at release and replay. Success audit commits in the release
transaction and contains no raw readings. Expired data is inaccessible.
Physical cleanup is separately invoked. The decision excludes production
retention and real-patient activation.

Prasanna owns `0007_forecast_manifests`, directly after
`0006_food_references`. Keep Phase 05 payloads and their digests intact.
See [the retention decision and coordination details](../forecast-manifest-retention-proposal.md).

## Gate H synthetic withdrawal and denial evidence — 2026-12-10

The owner proposes accepting a verified persisted revocation, authoritative
scope and source linkage, a restorable terminal snapshot and correlated
HTTP denials for the disposable synthetic scenario. This interpretation is
consistent with the governing contract when the existing persisted audits
are proved as well. It changes neither the consent rule nor the audit
requirement.

The required withdrawal audit is `control_change` on `consent_records`,
inserted by the database trigger in the control transaction. The required
denial audit is a scope-free `rejected` record with
`RESOURCE_UNAVAILABLE` and the HTTP correlation for each protected denial.
Forecast export and outcome evaluation must produce those records through
the application failure-audit path. The verifier checks the exact actors,
order, scope and absence of success. See [governance](../data-governance.md)
and the [preflight record](../integrated-terminal-qualification.md).
The elapsed experiment still requires explicit owner launch authorization.
