# Phase 05 and forecast release coordination

Review base: Archit c07c1e7cd54f4093df6f67c10fc1fee86153223f.
The forecast branch already serializes consent and exact CGM source approval
under migration 0007. Keep that migration and both memory payload versions.

## Required ordering

1. Establish the scoped principal and acquire the existing patient
   authorization lock. Consent changes take the conflicting patient lock.
2. Resolve exact source pairs from canonical revisions or typed extension
   references. Lock matching data-source rows, ordered by source reference
   and version, with PostgreSQL FOR SHARE. Source approval UPDATE takes a
   conflicting row lock even when only a non-key column changes. Verify
   approval after acquisition.
3. Recheck evidence membership and exact revisions. Fresh capture rechecks
   successors and applicable eligibility. Saved replay preserves pinned
   membership and checks current approval independently.
4. Commit required audit and protected writes in the same transaction.
   Return protected results after commit.

Do not use FOR KEY SHARE for source approval. Do not lock canonical and
extension sources in separate passes: sort and deduplicate their union.
If a dependent product approval is withdrawn through a distinct operation,
coordinate its lock and include its exact revision independently of the
observation's source version.

## Compatibility boundary

Archit’s capture/replay currently calls verify_sources for canonical evidence
and verify_extensions for typed context. These are approval checks, not
source row locks held through audit commit. The existing 0007 helper is
intentionally CGM-only and assumes twelve input revisions. It cannot safely
stand in for a generic memory source-lock helper.

For v1, derive the source pairs from existing source revision IDs without
adding fields to the payload or recalculating original digest data. For v2,
use the original typed extension references alongside the canonical
membership. Recheck that the source binding still matches stored source
identity and version. Preserve both encoders, ranking, definition hash and
frozen membership. Treat absent context in v1 as unavailable evidence.

## Qualification to run on Archit’s targeted patch

For each payload version, test consent and source transactions in both orders.
Pause release at inference/ranking to let withdrawal commit first. Expect
denial and no success audit. Pause release immediately before mandatory audit
after the locks are held. Confirm the competing update is blocked in PostgreSQL,
commit release, then confirm subsequent replay is denied. Include an extension-
only source in v2 and confirm old snapshot JSON and digest bytes are unchanged.
Do not publish or merge a change to Archit’s branch from the forecast workstream.

The forecast concurrency suite supplies real PostgreSQL evidence for this
lock pattern. It does not qualify the missing memory source-lock patch.

## PostgreSQL probe on both current payload versions

An isolated c07c1e7 checkout, with migration 0007 and its readiness allow-list,
retained both a legacy manifest and a typed extension manifest. The release
probe paused each replay immediately before audit. The applicable source
approval UPDATE committed while that replay was paused, and the replay
still succeeded. Subsequent replay denied access in both cases. This is a
source serialization gap in the current memory implementation, not a digest
or membership regression. The v2 probe withdrew the extension-only source,
and the v1 probe withdrew the original canonical source version.

The same test verified both consent orderings for both manifests. Withdrawal
before authorization denied replay. Withdrawal after release acquired its
patient lock waited until the successful audited replay committed. The next
replay was denied. The disposable probe made no changes to either encoder.

Run the isolated probe with the retained test patch against
tests/integration/test_milestone_d.py after applying the migration and its
readiness allow-list to the isolated checkout. Select
confirmed_meal_and_import_feed_memory_snapshot using scripts/run_database_tests.py.
The source section intentionally demonstrates the gap. Invert its expectation
to require blocked source UPDATE when qualifying the coordinated fix.

## Integrated resolution

The integration candidate selectively imports the typed memory changes from
Archit's c07c1e7 history with original authorship. Migration
`0008_scoped_source_locks` succeeds `0007_forecast_manifests`. It is needed
because FOR SHARE requires an UPDATE privilege that the runtime role
intentionally lacks. The scoped SECURITY DEFINER helper takes only bounded
source pairs and requires current patient authorization. Runtime receives
EXECUTE only. The helper locks one sorted union of exact source pairs and
checks approval from the locked tuples.

Capture and replay acquire patient authorization, then the source union,
then the existing Milestone D insulin advisory lock when a product revision
is involved. Source verification and extension/product revalidation run
before the mandatory audit and commit. Versioned memory payloads and digests
are unchanged. The real-service regression observes PostgreSQL blocking
with pg_blocking_pids for v1 canonical and v2 extension-only withdrawals.
