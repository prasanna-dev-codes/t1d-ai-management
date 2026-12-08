# Milestone C synthetic integration report

**Disposition:** Conditional GO for continued isolated engineering. NO-GO for Phase 05 activation or claiming V2-compliant historical replay.

## Inputs and reconstruction

The public GitHub branch tips verified on 2026-12-08 were main `2051fe7e3de22ac895dd252cf526877967f7e5e5` and Archit `3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa`. The owner-only recovery snapshot contains 74 pre-existing dirty paths. A separate temporary clone restored their paths, file modes, sizes, digests and porcelain status. All original paths, status and HEAD still matched. The prior bundle SHA-256 was verified, Git reported a complete history, and the isolated integration clone passed `git fsck --full`. Both historical tips remain reachable as local refs. The isolated candidate is a selective reconstruction on main with Archit provenance, and retains the Archit branch separately.

### Inventory and proposed publication sequence

The protected change inventory enumerates all original paths. Its classes are 14 V2/governance, 18 Phase 03 research implementation, 12 Phase 03 candidate application/tests, 21 research reports and generated evidence, 3 human review tooling, 4 independent benchmark tooling, 1 shared README kept local and 1 Finder metadata file excluded. There were no raw model/archive extensions in the inventory. A targeted secret-pattern scan had zero matches. Twelve files contained local or Kaggle path markers. The local notebook had four code cells and zero embedded outputs. The scan is a filter, and public release still requires a content and rights review for evidence, private resource references and possible identifiers.

1. Adopted V2 governance and documentation.
2. Phase 03 candidate worker/API, disabled frontend and qualification tests.
3. Separate pilot code and synthetic tests. Keep checkpoints, notebooks containing private material, source images and raw reports outside Git.
4. Evidence reviewed for rights, provenance, local path removal and disclosure. Human-review and independent collection tooling follow their proposal/assets and permission gates. Published templates must contain no live participant or custodian data.
5. Phase 05 synthetic dependency closure with generated contracts and its locked dependencies. Follow with temporal repair and independent activation review.
6. Reconcile README in a separate owner-approved change. Keep Finder metadata and private evidence out of Git.

This workspace reconstructed only groups 1, 2 and 5. Generated memory schemas were produced from backend contracts. No V1 field was redefined. The original README was preserved in the recovery snapshot.

## Integration boundary and conflicts

The reviewed Archit range includes 17 commits across Phases 05–08. Imported only the Phase 05 package, memory router, service and store, migration 0003, graph and vector support, evaluation, ADR and tests. The original V1 ingestion, revision chain, auth, study header, confirmation and bounded/ephemeral vision remain authoritative. Phase 05 routes require explicit factory opt-in in test mode, and default app construction mounts neither memory nor Phase 03 candidate routes. The forecast router/service, forecasting package, personalization/simulation imports, workflows and advanced configuration were excluded.

- `app.py`: retain candidate integration and authorize the two memory routes through existing scope and current auth. Add explicit test-only wiring. No other router was imported.
- `config.py`: only the graph loopback endpoint/credential group is copied. No graph connection at default construction.
- `db/session.py`: readiness recognizes verified 0002 or 0003. Memory requires 0003 tables. 0001/0002 migrations are unchanged.
- Dependencies and contracts: only `t1d-memory` and Neo4j driver 6.4.0, with transitive pytz 2026.6, were added to the lock. The graph driver supports the existing Bolt adapter. Resolved dependency and upstream licence review remains a release task. No forecast dependencies or schema were generated. Synthetic fixtures qualify the current environment, and release CI remains outstanding.
- Historical V1 files and ADRs were preserved. Earlier V2 research evidence predates the now verified Phase 03 isolated candidate and is historical evidence. The separate candidate route is experimental and deliberately outside the generated V1 API schema.

## D01 engineering failure and patch proposal for Archit

Occurrence, raw source/device time, recording time, optional receipt time, ingestion/availability and transaction visibility serve different purposes. V1 PostgreSQL stamps ingestion and acceptance before commit. Phase 05 selects known revisions using `available_at <= cutoff` and rank-before-occurrence/quarantine filtering. It rebuilds candidates and rechecks current access and canonical evidence. The underlying retrieval transaction does not pin immutable committed input membership. Its second history read only checks the currently returned evidence IDs if history changed, allowing rank inputs to change without proving the evidence set was reproduced. A database-stamped episode availability is also distinct from proved visibility of its inputs.

The real PostgreSQL characterization paused a meal correction after the database timestamp was assigned and before commit. The same request cutoff first returned two episodes. After committing the correction it returned one. This test passes by reproducing the defect, and acceptance item 12 fails.

Review the following patch boundary with Archit before activation:

1. Define versioned protected snapshot records with scope, captured cutoff, committed source and derived revision membership, eligibility and reasons, transformation/episode versions, and digest. Capture membership in a consistent database read. Do not infer historic commit visibility from time stamps. Bind request/result to the snapshot ID or label unpinned reconstruction as unverified, following the agreed operation contract.
2. Select latest known revisions inside the snapshot before occurrence/quarantine filtering. Preserve intentional suppression. Reuse one revision/outbox reconciliation path to tombstone invalid manifests and update derived indexes. Define projection watermarks against canonical generation and validate exact evidence membership and ranking inputs.
3. Recheck current access, consent, policy and canonical release eligibility in a current transaction independent of the historical snapshot. Withhold on required audit failure. Define an audit/revocation linearization point and retry behavior. Pin graph/index profile versions and document availability and absence. Never silently downgrade hybrid retrieval.
4. Add acceptance coverage for changed candidate pools, stale/tampered vector and graph rank inputs, asynchronous reconciliation and current-policy withholding while preserving immutable historical membership. Replay blocked by policy must not rewrite the historical manifest. Jointly approve retention, isolation and schema/reason code choices.

The current explicit rebuild and read-time checks demonstrate a path forward, but no outbox consumer or approved snapshot retention/storage was adopted. There was no direct coordination message or sign-off from Archit in this task.

## Milestone D handoff

[Contract proposal](milestone-d-contract-proposal.md) defines versioned food identity, sourced nutrition reference, measured portion, meal revision and calculation contracts, along with CGM, actual delivery, settings, activity and sleep history. Prasanna owns meal/food/nutrition work. Archit owns temporal and metabolic review. Expanded CGM and insulin ownership remains proposed, subject to team confirmation. Joint approval of the shared revision envelope, reason registry and migrations allows parallel synthetic fixture design. There are no Phase 04 or expanded Phase 02 implementations in this slice.

## Acceptance register

Numbers follow the milestone brief.

1. **Pass** Original dirty files, modes, HEAD and porcelain matched both capture and isolated restore.
2. **Pass** Both original refs and objects are recoverable and verified from the complete history bundle.
3. **Pass** Real PostgreSQL, TimescaleDB and pgvector initialized and passed runtime-role, version and migration checks.
4. **Pass** Populated synthetic Phase 02 database upgraded from 0002 to 0003; the existing confirmed inputs fed a memory rebuild.
5. **Pass** V1 write/read and idempotency regressions passed. All 15 preexisting JSON definitions match; TypeScript changes add only memory types.
6. **Pass** Direct TimescaleDB chunk access remains blocked for the runtime role.
7. **Pass** Repeating Alembic upgrade to the existing head was safe. This checks the supported migration entry point.
8. **Pass** Populated downgrade was refused.
9. **Pass** Empty disposable migration ran up, down and up.
10. **Pass** Repeated/concurrent rebuilds kept one episode identity set and repeated graph rebuild inserted no duplicate rows.
11. **Pass** Eligible synthetic retrieval returned evidence through scoped HTTP and structured/vector/hybrid paths. This was unpinned timestamp reconstruction inside the test boundary.
12. **Fail** No immutable committed input snapshot. A pre-cutoff stamp with a later commit changed the answer to a repeated cutoff.
13. **Pass** The shared V1 repository regression checks a known quarantined correction suppressing its predecessor. Memory uses that query, with an additional memory stale-draft correction test.
14. **Pass for exercised stale canonical evidence** Canonical correction and source withdrawal withheld stale episodes. Tamper-proof rank inputs and full projection reconciliation remain unqualified.
15. **Pass** Missing identity and foreign study/patient scopes were denied.
16. **Pass** Read scope can retrieve and cannot rebuild.
17. **Pass** Consent and mandatory retrieval audit failures withheld evidence. The real database permission revoked for the audit test was local to its disposable database.
18. **Pass** Stopping the real disposable Neo4j container caused explicit unavailable for hybrid retrieval. Restart and idempotent rebuild restored hybrid retrieval. The tested path returned no implicit structured fallback.
19. **Pass on unchanged inputs** Repeated identical synthetic retrieval matched episode evidence/order and reasons. Two independent synthetic evaluator outputs also matched after excluding latency fields. Strict replay under changed visibility is the failure in item 12.

The broader release gates remain open for exact-candidate CI, protected snapshot design, independent relevance, approved public evidence and separately authorized operational access. No support for clinical use follows from these checks.

### Consent serialization

The first in-flight withdrawal fixture expected revocation to commit while retrieval held the patient row lock. It returned an unavailable result after blocking. The corrected concurrent test observes the PostgreSQL lock wait, lets the authorized audited read serialize first, verifies withdrawal committed, then verifies the same request is denied. This is the behavior of the unchanged Phase 02 lock/audit boundary. It does not prove that a withdrawal request instantly cancels an already authorized read. Any stronger cancellation policy requires shared approval and a separate acceptance test.

### Dependency inspection

Installed metadata reports the Neo4j driver 6.4.0 as Apache-2.0 AND Python-2.0, and pytz 2026.6 as MIT. The initial offline lock resolution lacked transitive metadata. Resolution against the configured registry and installation into a fresh isolated environment succeeded. The lock delta contains these two registry packages and the local Phase 05 package. The existing Node 24 dependency environment was reused. Historical workstream CI provides context, and this task produced local evidence only.

### Local commit lineage

- `326a540` — reconstruct adopted V2 planning baseline.
- `f93f99f` — reconstruct isolated Phase 03 candidate and frontend.
- `ce22e61` — integrate Archit Phase 05 for explicit synthetic test execution, including the D01 race characterization.
- `941350d` — add real graph outage test and the first in-flight consent fixture.
- `0525f90` — verify real consent withdrawal serialization and post-commit denial.
- This report and the Milestone D proposal are a documentation-only commit after the verification tip.

### Proposed implementation files for temporal closure

Keep migrations 0001–0003 immutable. Propose a follow-up migration for protected snapshot membership and digest fields after deciding retention, lineage and reconstruction semantics. Extend `db/repository.py` with an explicit consistent committed-read boundary. In `memory_store.py`, separate snapshot capture from projection materialization and bind rows and graph/index generation to canonical membership. In `memory_service.py`, use snapshot-backed input selection, then current reauthorization and mandatory audit at the release boundary. Update `memory_router.py` and the Phase 05 Pydantic contracts only after approving request/result compatibility; use a new version for incompatible semantics. Extend `tests/integration/test_memory.py` so the real crossover test proves stable membership, and add separately verified policy withholding, projection tampering, and fail-closed audit cases.

## Final executed checks

Application/test commit `0525f9056b73564d8b7d57d08af61e50c87a7a89` had 161 passing non-ML backend/vision/memory tests via `python -B -m pytest -q -p no:cacheprovider -m 'not ml' --ignore=tests/integration`. The full disposable service runner `python -B scripts/run_memory_tests.py -p no:cacheprovider --tb=short` passed all 64 integration tests, including the installed Chrome browser smoke test. That browser used a separate Node 24 web copy with identical sources and generated contracts. The prior standalone research training and human-review tooling were outside the reconstructed candidate.

On Node 24.23.0, `npm run test:web` passed 36 tests; `npm run typecheck` and `npm run lint` passed. `ruff check --no-cache .`, scoped Ruff format, strict mypy across 76 source files, `git diff --check`, and `python -B scripts/export_contracts.py --check` passed. Neither clinical training nor any external release CI ran. The code and regression evidence are local.
