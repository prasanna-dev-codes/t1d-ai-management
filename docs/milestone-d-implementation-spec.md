# Milestone D parallel implementation specification

Review and approve the [joint contract matrix](milestone-d-joint-contract-matrix.md) and allocate revisions after 0004 before schema work. Start with disposable synthetic PostgreSQL and generated API contract fixtures.

## Prasanna — Food, nutrition and interfaces

Build provisional/approved food catalogue review with ambiguous labels, manual single and mixed meal entry, explicit measured portions, reference revision storage and a deterministic versioned nutrient calculation with typed missingness. Reuse the existing authorized meal/revision confirmation path. Build the initial dashboard with measured-time CGM context, ingestion results, manual meal review and separate planned/actual injection controls. CGM upload opens preview and requires explicit commit. The UI displays scoped errors, missing fields and feature status. Implement as separate API-domain and UI changes with generated contracts.

## Archit — Historical import and backend records

Qualify candidate Abbott historical export formats and supported clock/units using authorized fixture evidence. Build independent preview and atomic commit paths onto Phase 02 canonical ingestion. Track immutable import history, file digest, exact duplicates and conflicting revisions. Add versioned insulin product references, explicit actual and planned history and correction/cancellation, independently governed clinical settings history, and timestamped activity/sleep/context. Add reviewable compatibility adapters through the existing auth and audit path. Keep expanded Phase 02 backend ownership subject to joint confirmation.

## First integrated vertical workflow

1. Enroll a synthetic subject and apply authorized study scope, consent and roles. Verify unauthenticated and foreign scopes are denied and writes require a write grant.
2. Preview an Abbott-format fixture containing duplicate rows, gaps and an ambiguous timestamp. Confirm only permitted rows, record the batch status/digest, and verify identical retry and conflict outcomes. The dashboard shows the measured times, units and gaps.
3. Enter a mixed meal manually with weighed components, versioned nutrition reference and human review. Confirm on complete valid inputs; correction creates a revision with prior lineage. An ambiguous identity or unsupported unit does not gain inferred nutrients.
4. Record actual reported delivery and a separate plan or cancellation against verified product revisions. Verify explicit known/unknown values, history and audit. No derived treatment recommendation.
5. Check the combined timeline against the exact source and meal revisions. Revoke consent and verify subsequent access is denied. Re-run direct chunk and V1 API isolation, upgrade/rollback checks and browser-level validation.

Supply synthetic fixtures, signed acceptance results, generated schemas, migration and rollback order, and the list of unsupported formats/states. Phase 03 activation and live Abbott connectivity are outside the workflow's required dependencies.
