# Milestone C closure qualification

**Engineering scope:** disposable synthetic services and test-only API. **Formal closure:** pending joint policy approval, exact-candidate release CI, and unresolved platform and scope gaps below. Phase 03 and Phase 05 remain off by default. No Phase 06–08 routes were added.

## Handoff and recovery

The supplied handoff was the adjacent ZIP. All seven manifest entries and ZIP extraction verified. Both standalone review copies matched the exact patch import. The verified closure patch SHA-256 is `6fb671a8e068fa14de1c4c659e198848a7b04aa7a0cfc3d6115005e9be132edb`. Main was `2051fe7e3de22ac895dd252cf526877967f7e5e5`, the original Archit workstream was `3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa`, and the isolated starting commit was `80b25d9f4c21cca77cca6933b5c453fec3748e32`. These are verified local refs. The baseline patch yields the isolated starting tree `35e46f3d274484889609b804119acb55a3dce5dd`, and Archit's exact patch yields `f86921ecd2ca3f53e46e73b65cbb4343084f1a6c`. The original patch is its own local commit. The existing bundle and all 74 original dirty paths verified. A new protected copy saved the exact original dirty bytes and recoverable history for both workspaces. The original remains 9 modified tracked, 65 untracked and 0 staged.

## Integration and migration decisions

- Imported Archit's implementation and fixtures directly. All 21 existing generated JSON definitions are identical to the pre-closure candidate, and TypeScript only adds snapshot types. An intermediate follow-up temporarily moved the existing ranking field, which the structural check caught and a dedicated local commit restored. The existing V1 API, auth, canonical ingestion and vision code remain in place.
- Moved fixture SQL to real single-head Alembic `0004_memory_snapshots`, parent `0003_memory`, as reserved in Archit's handoff. It adds a scoped patient/study FK, digest and bounded manifest, capture/expiry constraints and indexes, FORCE RLS, runtime SELECT/INSERT only and an immutable update trigger. Privileged deletion remains a governance operation. Downgrade requires a disposable empty database. Revision references inside the manifest are validated at capture and replay by the canonical service, and are not normalized into duplicate canonical data. Tests use migrated tables.
- Captures use a PostgreSQL repeatable-read view, server-assigned cutoff, and exact source and query meal revisions, candidate manifests and ranking inputs. Profile, definitions, ranking, embedding and graph watermark capture relevant versions. Snapshot identity and result digest bind replay. Replay works from saved inputs and validates supported versions, sources and current authorization. The legacy timestamp API remains intact, and is insufficient for exact arbitrary history reconstruction. The separate strict capture API accepts no client historical cutoff, and strict replay without an existing snapshot returns unavailable.
- Authorization and successful audit serialize at the release transaction. Withdrawal wins if committed before release authorization, and the result is withheld. When capture wins the lock, the snapshot and mandatory success audit commit before the withdrawal can proceed. Later replay checks current consent. The database boundary makes no promise about in-transit network responses.
- Trial expiry defaults to 24 hours and is configurable from 1 to 86400 seconds under the test-only feature. The bounded range is a conservative candidate policy and awaits approval. Expired rows are ineligible even before physical purge. No purge job or production policy was added. Propose privileged expiry purge and scoped erasure before deleting the subject, with governed backups and audit retention reviewed separately.
- The separate CI patch SHA-256 `366b1111d1ce89a7d29dc9a7b4ec7cfba7d9d5230a931f67faf531504bd280c2` yields `9d086c1fbd00114bcbbb797a77314572be0494f5` on Archit's workstream tree. The isolated checkout lacked its target workflow. Added a focused memory workflow with the intended 07/08 filters and triggers for application code, migrations, contracts, locks and tests. It exercises memory and does not import later serving or claim later-phase qualification.

## Security and Windows

The pinned Next.js 16.4.3 production build reproduced `SecurityFatalError` from the framework npm-advisory check. The official November advisory range includes 16.4.3 and identifies 16.4.5 as the minimum patched release for that advisory set. The separate dependency commit updates Next.js and its paired ESLint config to 16.4.5 and keeps React and unrelated versions fixed. The normal production build was used without bypass. [Official release](https://github.com/vercel/next.js/releases/tag/v16.4.5) · [Representative official advisory](https://github.com/vercel/next.js/security/advisories/GHSA-mfr8-8qww-v76h)

Archit's early Windows run recorded symlink privilege and multiprocessing cleanup failures. The suspect test and worker code are byte-identical between main, Archit's workstream and the closure candidate. The focused Mac symlink, deadline and cleanup checks passed. The symlink fixture creates a link before testing rejection. Windows Developer Mode or the relevant account privilege affects that step. The process cleanup root cause and current Windows outcomes remain unverified without a Windows rerun. Reproduce the original Windows invocations at the exact code SHA and record privilege mode, Python version, failing test and traceback. [Python Windows symlink documentation](https://docs.python.org/3.12/library/os.html#os.symlink)

## Joint decision and release checklist

Record approval of serialized release, trial expiry and deletion plans separately from broad research retention, and approve the fresh/replay API and incompatibility reason behavior. [Joint matrix](milestone-d-joint-contract-matrix.md), [implementation specification](milestone-d-implementation-spec.md) and [roadmap amendment](v2-execution-roadmap-amendment.md) are review proposals. Phase 05 engineering evidence does not establish empirical or clinical readiness.

Before publication, confirm repository visibility, sensitive-data and artifact rights, approved migrations and exact code SHA. On a governed CI host, checkout that SHA and run the existing foundation jobs plus the synthetic memory qualification workflow, retaining logs tied to the ref. Execute Windows vision checks and Chrome with approved external fixtures in the appropriate private runner. Because this task did not push, no hosted candidate CI was triggered.

The repeat npm audit on the minimal updated lock no longer lists Next.js. Eleven separate findings remain, including critical `cross-spawn` and high `ws`. They require separate dependency-scope and release review. No overall dependency-security clearance is recorded.

For exact-candidate release reproduction, run these commands in an approved isolated clone with Node 24, Python 3.12 and Docker:

```sh
git rev-parse HEAD
uv sync --locked --all-packages
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked python -B scripts/export_contracts.py --check
uv run --locked python -B -m pytest -q -p no:cacheprovider --ignore=tests/integration
uv run --locked python -B scripts/run_memory_tests.py -p no:cacheprovider --tb=short
npm ci
npm run test:web
npm run typecheck
npm run lint
npm run build
```

Review the skip list. Enable the existing test-only browser fixture variables only on an approved private runner with the locally qualified browser, Node 24 web copy, approved bundle and research fixtures. Retain command outputs keyed to the exact SHA.

## Real-service acceptance register

1. **Pass** pre-cutoff stamp and later commit observed under synchronized transaction barrier.
2. **Pass** replay preserves original evidence and digest after the late commit.
3. **Pass** fresh capture after the late commit excludes the superseded episode.
4. **Pass** snapshot capture suppresses the previous episode after a known quarantined correction, while prior saved replay retains its original evidence.
5. **Pass** valid query-meal correction committed during ranking withholds the result. The original patch fixture used a recorded time earlier than occurrence for this parameter, which hit V1 timestamp validation; only the fixture time was corrected.
6. **Pass** concurrent historical candidate correction withholds fresh release.
7. **Pass** barrier-synchronized captures generate distinct identities and matching evidence.
8. **Pass on vector path** tampered pgvector scores withhold new capture and do not taint saved replay. Separate adversarial Neo4j score injection was not run.
9. **Pass** stale episode evidence is withheld before explicit rebuild.
10. **Pass** committed withdrawal during ranking prevents capture release.
11. **Pass** capture holding the release lock commits snapshot and audit before waiting withdrawal proceeds.
12. **Pass** current authorization denies replay after withdrawal.
13. **Pass** required audit insertion failure atomically withholds capture or replay.
14. **Pass** snapshot insertion failure leaves no successful audit and no successful result.
15. **Pass** missing snapshot returns unavailable.
16. **Pass** real database clock expiry, configurable short trial and normal default covered.
17. **Pass** cross-patient replay is denied.
18. **Pass** cross-study replay is denied.
19. **Pass** real Neo4j outage denies fresh hybrid retrieval and preserves eligible replay of saved evidence.
20. **Pass** restart and rebuild restore fresh hybrid operation without duplicates.
21. **Pass** fresh Python process recreates service/database clients and reproduces saved results.
22. **Pass** repeat replay after projection rebuild preserves normalized result digest inputs.
23. **Pass on version mismatch** unsupported ranking version withholds replay. This profile uses deterministic ranking, not a trained model.
24. **Pass** source approval withdrawal blocks replay.
25. **Pass** migration immutable update trigger rejects snapshot mutation.

The database suite also covers fresh upgrade, populated upgrades from 0002 and 0003, repeated upgrade, empty downgrade/upgrade, populated downgrade refusal, existing ingestion/revisions and V1 API, and direct chunk and snapshot scope isolation.

## Final local regression totals

Software/test SHA `e77a9aeae1df15d97f14131cd3e3257287e6d733`. Final runs passed 165 backend/vision/memory tests, all 76 real-service integration tests including Chrome, and 36 frontend tests. Ruff lint and formatting, strict mypy across 78 files, generated contracts, Node 24 frontend lint and typecheck, and the normal production build passed. Locked Python sync also passed in a fresh environment. The report-only commit follows this evidence SHA.

## Local change lineage

- fa8f64e Import Archit committed memory snapshot handoff
- 5f3ce3e Migrate snapshot schema and qualify retention and legacy contracts
- e8ae1a0 Qualify memory in scoped CI and cover Phase 07 and 08 paths
- a905806 Update Next.js and its ESLint configuration to 16.4.5
- 723f7c4 Preserve the existing V1 retrieval ranking field
- fb0ef71 Verify snapshot replay in a fresh process after projection rebuild
- 67cd00c Prepare joint Milestone D contract and execution proposals
- e77a9ae Qualify quarantined revisions and snapshot authorization lock ordering
