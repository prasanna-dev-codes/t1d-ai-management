# Controlled branch integration

Proposed only. No integration, recovery copy, service startup or migration execution is authorized by this documentation.

## Recoverable baseline and isolated context

Before any later integration, obtain approval for an access-controlled local recovery copy. Record full main/workstream commit IDs and verified ancestry. Preserve Git objects and refs needed to restore both histories, using a protected local bundle or equivalent verified repository backup. Separately preserve tracked modifications (including binary changes and index state if present), every untracked Phase 03 path and all ten V2 drafts by exact path and bytes. Include approved closure docs if present at capture. Exclude credentials, patient information and restricted datasets from integration materials and GitHub. Keep recovery artifacts local and protected.

Record content digests, file modes and inventory, verify backup objects and refs, and rehearse restoration in a disposable local context. Compare restored hashes and porcelain status to the captured baseline. A hash-only list is not a backup. Leave the original dirty checkout untouched. In a separately authorized isolated integration context built from the pinned main, retain Archit's original ref and commit ancestry and record the reviewable integration lineage. Resolve the README overlap explicitly: review committed workstream hunks separately from the preserved local README diff; include only owner-approved edits. Never discard or transplant the local file automatically.

## Package, migration and projection strategy

Retain Archit's Phase 05 package placement and use existing API scope, errors and Phase 02 canonical storage. Review `0002_runtime_chunk_guard → 0003_memory`: requires the established TimescaleDB, pgvector, patient/study composite keys, roles and RLS. Check single-head ordering, identifier collisions with future extensions, runtime permissions, extension/column compatibility and restoration from an existing populated synthetic Phase 02 database. Keep previous migrations immutable. The branch downgrade refuses populated databases and restricts rollback to an empty disposable test database; restore from a verified backup for populated recovery.

PostgreSQL owns canonical revisions and audit. Archit owns memory migration and the single projection reconciliation path using canonical revision/outbox changes, idempotent rebuild, irreversible invalidation where appropriate, and final canonical rechecks. The slice must verify how the existing explicit rebuild handles stale projections; any automated consumer is a separately reviewed extension. Neo4j and pgvector are derived. Graph outage is explicit and fails closed unless a separately qualified structured-only profile is enabled. Audit records capture operation, scope, outcome and lineage references without raw medical payloads. Failed required audit withholds the result.

## First integration slice

Subject to separate authorization, integrate existing synthetic confirmed-meal fixtures, scoped rebuild/retrieval routes, canonical evidence rechecks, memory migration, authorization/audit controls and synthetic evaluation fixtures. Keep default configuration closed. Forecast serving, simulation, vendor imports, new clinical records and patient-facing insulin outputs are out of scope.

## Acceptance tests

1. **Dirty checkout:** restore the approved local recovery copy in a disposable context and compare status, inventory, modes and digests, including README, untracked Phase 03 work and all ten V2 drafts. Original checkout stays byte-identical.
2. **History:** verify original workstream ref resolves to the pinned SHA and its ancestors are preserved in the approved integration lineage.
3. **Real migration:** seed Phase 02 on disposable PostgreSQL/TimescaleDB/pgvector, upgrade from 0002 to 0003, verify one head, RLS and extensions. Verify populated downgrade refusal and empty disposable round trip.
4. **V1 regression:** consume preexisting history and write/read supported Phase 02 events with unchanged client schemas, status and idempotency.
5. **Rebuild:** repeat with identical scoped inputs; no duplicate eligible episodes or vectors.
6. **Cutoff:** use committed pinned revisions. A transaction stamped before cutoff and committed afterward cannot alter the captured snapshot. A later correction becomes eligible only at its appropriate cutoff.
7. **Quarantine:** latest eligible quarantined correction suppresses its predecessor; a reviewed follow-up appears only when eligible.
8. **Projection integrity:** stale/tampered vector or graph evidence cannot be returned after canonical recheck.
9. **Isolation:** use two studies and two patients; no foreign data, evidence or direct Timescale chunk bypass.
10. **Authorization:** missing identity returns 401; foreign or denied scope is non-disclosing. Read-only grant cannot rebuild.
11. **Revocation:** revoke during retrieval and retry; withhold evidence and reapply current authorization.
12. **Dependencies:** database and graph faults produce documented redacted unavailable/abstention results, without stale fallback.
13. **Audit:** force required audit failure; no research result is released.
14. **Logs:** synthetic sensitive markers are absent from operational logs and errors; protected audit retains opaque references.
15. **Neo4j:** use real disposable Neo4j; interrupt and restore connectivity and verify fail-closed behavior and idempotent rebuild after recovery.
16. **Generated contracts:** check generated TypeScript/JSON and V1 compatibility; allowlist exactly the approved routes.
17. **Browser:** run the existing vision flow in a browser with synthetic fixtures; verify default-deny/model unavailable behavior and no regressions to file validation.
18. **Reproducibility:** run pinned synthetic evaluation twice and compare episode IDs, ranks, reasons and aggregate results while excluding nondeterministic wall-clock metrics.
19. **CI:** collect job names, executed suites and outcomes tied to the exact candidate SHA; require passing relevant real-store, frontend, contract and regression checks.

Stop on scope leakage, unexpected dirty paths, migration drift, unsafe defaults, unauthorized feature enablement or missing audit evidence. [Decision register](decisions/v2-decision-register.md)
