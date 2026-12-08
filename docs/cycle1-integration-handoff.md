# Cycle 1 review handoff

Shared base is Milestone C `b2bd28458a4cfa02c27e166bacafff3e9dfa0212`. The difference from tested software SHA `e77a9aeae1df15d97f14131cd3e3257287e6d733` is the closure report alone. The original dirty checkout and prior integration workspace remain separate.

## Use the candidate

The independent nutrition domain supports exact alias matching, ambiguous localized identities, append-only in-memory revisions, preparation and ingredient scope, reviewed provenance, withdrawal, historical inspection and missing values. References use fictional engineering fixtures and a positive explicit mass basis. No approved production food/composition source or Gemini implementation was found in this candidate. No classifier mapping was promoted. The image estimator seam is only an explicitly injected, default-off synthetic callback. It records model, prompt and input provenance. Measured confirmation requires weighed inputs and human review and does not infer ingredients. Estimates must be independently corrected or replaced by a measured value before this V1 path.

Mass is decimal grams or kilograms. Reference inputs accept bounded decimal values with at most six fractional digits. Convert mass, scale each supported nutrient by explicit basis, round each component to three places with half-even, then sum the rounded components so V1 aggregate validation remains exact. Unsupported volume or unknown required nutrients prevent projection to confirmed V1. Nutrient reference uncertainty is kept separately from the point value. No combined uncertainty model or FPU formula is approved. FPU is unavailable.

The V1 adapter creates validated confirmed payloads for an existing trusted caller. Canonical DataService owns authorization, timestamps, provenance, audit/outbox, idempotency, persistence and stale predecessors. The browser is a synthetic in-session workflow with no API connection, persistence or parsing of the selected CSV. It includes dashboard, meal review/correction, CGM example preview/history, planned versus reported injection states, context and timeline. The proposed contract fixture provides the shared fields for Archit review; it is not a published API schema.

## Joint decisions and scope

Keep `0004_memory_snapshots` as head. Reserve proposed 0005 for Archit's expanded canonical data and proposed 0006 for reviewed food and nutrition after joint sign-off. This branch does not add migrations or edit generated V1 contracts. Confirm field bounds, rights/approved reference lookup, supported units and locale, provenance, rounding, nullability and typed error cases before writing shared API or DDL. Review the legacy adapter's opaque revision encoding `identity:rev:number` before promoting it outside synthetic tests. Persisting a full audit-ready rationale and uncertainty record requires the approved contract.

Archit should compare historical Abbott preview/commit and actual/planned event APIs with `tests/fixtures/cycle1-proposed-contracts.json`. Prasanna should wire the meal UI only after compound references and grants are agreed. Then qualify the complete browser-to-database workflow, including the real Abbott mapping, clinician-governed settings, authorized context and access withdrawal. Mock browser coverage cannot qualify those services. Historical memory stays test-only. Phase 03 remains disabled by default.

## Release follow-up

The 7.1.2 cross-spawn and 8.23.0 ws overrides are locked transitive development dependencies of ESLint and jsdom respectively. The Windows subprocess issue is relevant to tooling, and the ws dependency is in the DOM test environment here. The production application has no direct dependency on those packages. ESLint 10.16.0 removes the prior ESLint/config-array findings. The final recorded audit retains seven moderate TypeScript ESLint/minimatch-related entries. Trying a separate TypeScript ESLint 8.73.0 override did not clear the actual installed advisory paths. The candidate preserves the verified lock rather than applying a broader unqualified version or peer change. [cross-spawn advisory](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) · [ws advisory](https://github.com/advisories/GHSA-37g9-w4hg-h9qr)

Windows remains open. On an approved runner, verify exact SHA and run the symlink, deadline and worker-memory/cancellation cases in `tests/test_vision_core.py`, preserving real privilege and process diagnostics. On the approved exact-SHA hosted runner, run the unfiltered foundation and scoped memory workflows, full frontend build and the candidate browser regression with separately authorized artifacts. The workflow filters cover the touched backend, dependency, shared and test paths. Privacy approval and hosted results remain release requirements.

## Executed evidence

Software and test tip `0e5247ecc8ba485da762569686ea272fc1636906`. The final real-service runner passed all 78 tests, including PostgreSQL/TimescaleDB/pgvector, Neo4j, tested vision Chrome integration, V1 mixed meal idempotency and concurrent predecessor conflict. A first full run found the Neo4j container restart had invalidated the earlier port; the tampering test now resolves the current disposable port. It confirms a malformed graph score blocks fresh capture, saved replay remains intact, and rebuild recovers.

168 backend tests passed. On Node 24, 38 frontend tests, production build, typecheck and lint passed. Separate Chrome testing of the production build passed the synthetic mixed meal to timeline interaction. Ruff, mypy across 87 files, existing generated contract consistency and fresh locked uv sync passed. Windows and hosted CI were not run.

Original main is 2051fe7. All 74 dirty paths matched the closure manifest by bytes and modes. The loose backup's Finder metadata had drifted, so an owner-only tar backup was constructed from the still-matching original and verified entry by entry. The previously qualified workspace stays at b2bd284 with its existing local Finder metadata change. The port fix, security lock and synthetic work are on the separate Cycle 1 branch.
