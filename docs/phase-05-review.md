# Phase 05 implementation and verification register

Date: 2026-11-06. Owner: Archit. Branch: workstream/archit-phases-05-08.

The user authorized implementation, actual execution and branch pushes. No Phase
06 implementation, clinical dosing policy, deployment or main merge is included.

## Delivered software

Versioned episode assembly; reviewed Phase 02 meal/nutrient/CGM/context reuse;
explicit missingness and source lineage; PostgreSQL canonical manifests and
pgvector features; RLS and database-stamped availability; scoped Neo4j graph;
structured/vector/hybrid profiles; canonical rechecks; idempotent rebuild and
tombstones; authenticated/audited API; generated contracts; reproducible evaluation
and disposable actual-service runner. Operations, limits and erasure procedures
are in phases/phase-05-memory/README.md, with ADR 008.

## Executed evidence

- Local focused memory/API regression after moving Phase 05 to its own folder:
  65 passed. Ruff lint/format checks and strict mypy (68 files) passed; frozen
  workspace installation resolved the new package location successfully.
- Initial full Windows unit run: 137 passed, 3 failed. The memory route allowlist
  was fixed. Two existing vision tests hit Windows symlink privilege and
  multiprocessing cleanup issues; their code was not weakened or modified.
- Hardened implementation commit `6d2a915d9edc116d4430fdf33eeba12d02e23a0a`:
  [Research foundation](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/42090248829)
  passed backend, frontend and database jobs.
  [Actual-service qualification](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/42090248851)
  passed 54 integration tests against disposable PostgreSQL/TimescaleDB/pgvector
  and Neo4j services, including the authenticated API, lineage, withdrawal,
  tombstones and concurrent rebuild checks.
- The phase-folder reorganization retains this implementation and updates the
  workspace, lockfile, test discovery and CI paths. Exact commit checks are
  available in the branchâ€™s GitHub Actions history; earlier runs above establish
  implementation evidence, not verification of later commits.

## Evaluation interpretation and limits

Authored synthetic corpus: 80 episodes, 25 CGM samples each, 60 historical/20
query episodes. Relevance is exact food overlap, independent of ranking code,
not metabolic equivalence. Report precision/recall/nDCG@5, reciprocal rank and
measured in-process p50/p95 latency. These are not clinical relevance, expert
agreement, full-service latency or forecast benefit measurements.

No claim of perfection/clinical validation. Feature hashing is not a Sentence
Transformer. Context is traced/disclosed, not a physiology model. Real-data
permission, independent relevance judgments, larger patient/time-separated
evaluation, production identity and real-data retention remain research/governance
work. Bounded pools refuse oversized histories. Default identity is deny-all.
Review before advancing to Phase 06.

## Efficiency and evaluation refinement

Implementation commit `f104f0cb600719099c7febfab65f3ed7c2abfa40` passed
[all foundation jobs](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/42096403322)
and [56 actual-service integration tests](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/42096403327).
Local focused tests: 78 passed, including the judged-input CLI round trip,
invalid judgments, patient-cluster uncertainty and inclusive time-window boundaries.
Strict mypy passed 72 files, lint/format passed, generated contracts matched.
See [the efficiency/evaluation protocol](phase-05-evaluation.md) for measured
assembly speedups, verified SQL batching and scientific limitations. A subsequent
regression also covers context payload batching and exact source-version
withdrawal in the same transaction; its exact-head run is in branch Actions.
Research evidence is still synthetic. Better evaluation tooling does not establish
independent real-world relevance or forecast improvement.

## V2 qualification, 2026-12-09

- Shared baseline `260ab4f6ee2f05cf837bed921d508b0790620ee7` has one
  Alembic head, `0006_food_references`. The published
  [Archit baseline run](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48134186358)
  passed backend, database and frontend checks. On Windows, the Phase 05 and
  contract checks passed. The broader Windows run reported a vision fixture
  failure because the account lacks permission to create a symbolic link.
- The baseline handoff's capture and replay responses conform to the same
  schema and retain two historical episodes and the same digest with separate
  audit references. The real database regression now follows one snapshot
  across a late correction, replay, fresh capture and consent withdrawal. It
  checks that the denied replay writes no successful release audit.
- The current synthetic V2 ranking run used 60 historical episodes and
  20 queries. nDCG@5 was 0.163 for structured ranking and 1.000 for both
  vector and hybrid. The corresponding local ranking p95 values were
  1.05 ms, 3.25 ms and 3.34 ms. Exact food overlap defines the fictional
  labels and is closely related to the vector and graph features. These
  results measure the smoke test and in-process timing. Follow the
  [independent review protocol](phase-05-evaluation.md#independent-relevance-review)
  for research relevance and authenticated endpoint timing.
- Prasanna's [Cycle 2 commit](https://github.com/prasanna-dev-codes/t1d-ai-management/commit/9079d87ac02aab5979749526b574ffe9c1f64af2)
  adds transient committed canonical inputs alongside the existing snapshot
  API. Its separate
  [foundation CI](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48134186846)
  passed. Expanded Milestone D delivery and context still need a joint
  eligibility mapping before Phase 05 consumes those records. Current
  retrieval continues to use the V1 canonical meal, CGM, insulin and activity
  kinds. This Phase 05 branch makes no migration or API contract changes.
