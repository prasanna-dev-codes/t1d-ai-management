# Proposed Phase 05 committed retrieval and replay

Status is proposed for joint review and disposable synthetic qualification.
The adopted D01–D05 decisions and the 0001–0003 migration chain govern this
proposal. The test schema exercises the design before an Alembic revision is
reserved with Prasanna.

## Capturing and replaying evidence

- Capture starts a PostgreSQL repeatable-read transaction and establishes one
  committed view. It assigns a server-side occurrence and eligibility cutoff
  using the database statement clock. Recorded time, ingest time and eligibility
  time preserve their existing meanings. The PostgreSQL read view determines
  which rows actually committed in time to be observed.
- The existing canonical adapter resolves the latest known revision of each source
  chain, then checks occurrence, quality, approval and availability. The manifest
  saves the eligible revision IDs, the exact query meal revision and extracted
  foods and nutrients, the canonical candidate manifests, and the exact scores
  used by ranking. Definition hash, profile, limit, vector version and projection
  watermark bind the ranking inputs to the captured configuration. Structured
  retrieval uses a deterministic rule with no trained model.
- Capture ranks outside the read transaction. In a new read-committed transaction
  the service checks current consent, compares the canonical selection at the
  cutoff, checks that captured projections still match, and checks source
  approval and successors in a single statement. A change before that check
  withholds the result, including a change to the query meal. The final check
  defines the observed revision boundary. An update can still commit afterward.
  The saved manifest and required success audit commit together before release.
- Replay uses the snapshot ID and its verified SHA-256 digest to reconstruct the
  same underlying evidence, ranks, reasons and order. Every request gets a new
  audit reference. Replay also checks the reproduced result against the original
  result digest. It checks current scope, source approval, retained source
  revisions, expiry and supported transform versions. Supersession can change
  fresh retrieval without changing the earlier snapshot. Source withdrawal or
  a successful purge withholds replay while preserving the original audit trail.
- The existing cutoff-based operation still supports legacy queries. Its
  result format remains compatible. Late commits can affect a repeated legacy
  cutoff. The new synthetic capture and replay routes return a versioned envelope.
  An arbitrary historic timestamp has no strict replay guarantee without an
  existing committed snapshot or independently established commit visibility.

A timestamp alone loses membership after late commits. PostgreSQL exported
snapshots require a live transaction and do not provide durable replay across
processes. Revision IDs alone would still depend on mutable projection scores
and future software to reconstruct ranking. The selected bounded manifest
keeps the exact ranking inputs together with eligible canonical revision
references. It costs more storage than a list of IDs and requires governed
retention. It does not copy raw CGM payloads into the manifest.

## Proposed consent and response ordering

The capture read checks authorization against its transaction view. The
release transaction separately obtains the existing patient authorization
lock in read committed mode. A withdrawal committed before this gate blocks
release. If the gate wins the lock, the existing control triggers serialize
withdrawal after the audited result transaction. The guarantee stops at the
database commit boundary. Network delivery can occur later. Every replay
acquires current authorization and persists its own required audit before
release. PostgreSQL errors, audit failures, disallowed sources and unknown
manifest versions fail closed. This is a proposal for joint approval.

## Projection ownership, retention and migration

PostgreSQL owns episode membership and the replay manifest. A fresh hybrid
request requires a matching Neo4j watermark and graph evidence. Captured scores
must agree with canonical food overlap and the deterministic embedding within
the stated numerical tolerances. A fresh request during an outage returns
graph unavailable. A previously captured and still eligible snapshot can
replay its verified scores during the outage. Current read-time checks and the
scoped rebuild are the one projection reconciliation path for this slice.

The proposed synthetic trial expires captures after 24 hours. It limits each
payload to 8 MiB and keeps the existing event and episode bounds. Runtime
permissions allow scoped capture and read. A privileged governance operation
must purge expired rows and delete affected snapshots before controlled
patient erasure, including copies in governed backups according to their
retention policy. Audit references may remain under separately approved audit
retention. The trial has no scheduled purge. The retention period, deletion
authority, grace period, and operational procedure still need approval.

Review the [migration schema](../../infrastructure/migrations/versions/0004-memory-snapshots.sql)
as the input to a follow-up additive migration. Reserve the revision ID and
parent with Prasanna, verify the single-head order with Phase 04 and expanded
Phase 02, and update runtime migration eligibility with the agreed revision.
Use the existing disposable upgrade/rollback harness. Require a populated
upgrade from 0003, scoped permissions, immutable runtime writes, and an empty
disposable downgrade. Refuse populated downgrade and use tested backup
restoration for populated recovery. Keep historical migration files frozen.
