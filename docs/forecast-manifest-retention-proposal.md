# Proposed forecast manifest retention and release

Status is proposed for joint review. This proposal does not allocate an
Alembic revision or authorize activation, production retention or a new API.

Keep forecast evidence under the existing V2 snapshot principles. The initial
format records the committed cutoff, exact consumed CGM revisions, feature and
artifact identities, result digest, policy reference, expiry, scope and
opaque audit linkage. A digest of the complete canonical capture is provenance.
Exact reproduction uses the stored, ordered model inputs. The digest alone
cannot reconstruct excluded source rows or establish historical visibility.

## Retention decisions

- Specify an approved, versioned lifetime independently of Phase 05 for any
  permitted synthetic pilot. Allocate a lifetime only after coordination.
  Evidence and reproducible results should expire together unless separately
  approved. Check expiry using the database clock at release and replay.
- On consent withdrawal, deny subsequent protected reads immediately through
  existing authorization. A historical snapshot conveys no continuing access.
  A source withdrawal withholds dependent evidence even if consent persists.
- Expiry prevents access. Finalize an explicit deletion and audit retention
  schedule before rollout. Separate protected research payload deletion from
  authorized operational audit retention. Audit should retain identifiers and
  outcomes with no raw readings. Review erasure, backup expiry and legal holds.
- Grant access only to authorized scoped research roles. Never expose evidence
  through projections or direct storage. No forecast retention is inherited
  from the 24-hour synthetic Phase 05 policy.

## Proposed release transaction

Acquire the current authorization lock used for consent decisions, verify the
artifact and the manifest, recheck applicable source approvals and fresh source
membership, verify expiry and insert the required success audit and evidence in
one transaction. Return only after commit. Saved replay rechecks current grants,
consent and source approvals independently of its frozen membership. Coordinate
source-withdrawal lock ordering, retention, storage migration allocation and
any public API with Archit before wiring this path. Test both orderings of
concurrent consent withdrawal, plus failure and rollback paths in PostgreSQL.
