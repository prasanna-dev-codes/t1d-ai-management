# Proposed forecast manifest retention and release

Status is owner-approved for disposable synthetic research. This decision allocates an
Alembic revision and excludes production retention and patient-facing activation.

Keep forecast evidence under the existing V2 snapshot principles. The initial
format records the committed cutoff, exact consumed CGM revisions, feature and
artifact identities, result digest, policy reference, expiry, scope and
opaque audit linkage. A digest of the complete canonical capture is provenance.
Exact reproduction uses the stored, ordered model inputs. The digest alone
cannot reconstruct excluded source rows or establish historical visibility.

## Proposed owner policy

**Owner approved for disposable synthetic qualification.** Policy ID is
`synthetic-forecast-retention-v1`. Scope is a disposable synthetic-only
research pilot. It does not authorize production retention or real-patient data.

- Evidence and its reproducible result share one expiry boundary, 24 hours
  after authoritative database-backed capture. PostgreSQL time determines
  expiry at release and replay.
- Recheck current scoped authorization, consent and applicable source approval
  for every protected release. Consent withdrawal denies subsequent protected
  reads. Source withdrawal denies release of dependent evidence.
- Expiry denies access. Physical deletion requires a separately verified
  cleanup operation. Operational audit retention follows its separately
  governed policy.
- Required audit and the applicable release commit atomically. Audit records
  contain opaque identifiers and outcomes, with no raw CGM measurements.
- This policy is independent of Phase 05 retention, even where the durations
  match. Serving remains independently default-off.

## Migration and evidence coordination

The owner allocates `0007_forecast_manifests` with parent `0006_food_references`.
Prasanna owns persistence and migration. This allocation is exclusive to the forecast workstream.
The checked tips were shared V2 `260ab4f6ee2f05cf837bed921d508b0790620ee7`,
Archit Phase 05 `c07c1e7cd54f4093df6f67c10fc1fee86153223f`, and Prasanna
Cycle 2 `84392ba59ba8294ad91aeea3d051333b67f3ca2c`. All three end their
migration chains at `0006_food_references`. Recheck before allocation.

Archit’s branch adds a versioned Phase 05 payload with typed context extension
references and per-episode membership, while retaining the v1 decoder in the
existing storage. Coordinate canonical revision identity, extension reference
shape, source withdrawal checks, and expiry semantics before persistence.
Preserve both Phase 05 payload versions. Pin consumed CGM event revision IDs
for forecast evidence; do not reinterpret Phase 05 extension IDs as CGM IDs.

## Proposed release transaction

Acquire the current authorization lock used for consent decisions, verify the
artifact and the manifest, recheck applicable source approvals and fresh source
membership, verify expiry and insert the required success audit and evidence in
one transaction. Return only after commit. Saved replay rechecks current grants,
consent and source approvals independently of its frozen membership. Coordinate
source-withdrawal lock ordering, retention, storage migration allocation and
any public API with Archit before wiring this path. Test both orderings of
concurrent consent withdrawal, plus failure and rollback paths in PostgreSQL.

## Coordination notice for Archit

Prasanna owns `0007_forecast_manifests` after `0006_food_references`. Leave
that revision identifier to the forecast workstream. Forecast uses exact CGM
revision, source reference and source version, with study and patient on each
protected reference. Preserve existing v1 and v2 memory payloads and digests.
For shared withdrawal ordering, acquire existing patient authorization first,
then lock relevant source rows in deterministic source-reference/version order.
Source approval updates already acquire a conflicting row lock. Forecast uses
this ordering. Memory parity, including typed extension sources, still needs
coordinated review on Archit’s branch before integration.
