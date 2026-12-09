# Integration and trust-boundary review

Prasanna's published application head was `4a9a73a46b2a2828d4dc791494f5144754026094`. PR #4 ends at `146b677fdbc2203ddff17b5574e93eaf06e50693`. We applied its selected commits in order to a detached disposable copy of the application. All applied without conflicts and produced tree `72364df204f61e46a97e212c219916dac3bb4c89`, identical to PR #4. The advanced branch descends from that checkpoint. PR #4 and the application branch retain their original history.

## Instructions for the integrator

Review PR #4 as a unit against the recorded base, then review the advanced PR against PR #4. This preserves the commits and their dependencies. If the application moves, repeat the disposable replay and both service suites at the new base before accepting changes. The machine-readable manifest classifies every PR #4 path, includes blob SHA-256s and lists the exact commits. [File and dependency inventory](pr4-and-dependencies.json)

| Order | Commit | Purpose and dependency |
| --- | --- | --- |
| 1 | 806475b | Frozen memory experiment design |
| 2 | 1e75bfa | Synthetic release tests, frontend response handling and byte-stable fixture |
| 3 | 5383b0f | Frozen cadence and interval design |
| 4 | 98275ce | Memory comparison, reviewer packet tooling and synthetic results, depends on 1 |
| 5 | 5f1dc78 | Offline Phase 06–08 modules and shared test imports |
| 6 | d594672 | Correct test expectations for Cycle 2 evidence references and separate Windows path/privilege cases |
| 7 | ec6d600 | Separate memory evaluator module name, resolves collision with Phase 07 |
| 8 | 50d86b2 | Immutable artifact inventory and feature-parity evaluation, depends on 5 |
| 9 | 70c81e8 | Four-cohort and uncertainty evaluation, receipt-aware offline qualification |
| 10 | 5dbb500 | Personalization evidence verifier, monitoring inputs and aggregate tables |
| 11 | 593c1d6 | Offline safety, regional product and device evidence |
| 12 | d9ccb17 | Linux and Windows test discovery for the combined research packages |
| 13 | 146b677 | Governing qualification report, model card and prospective protocol |

The complete PR #4 delta contains 118 paths. The deployed API sources, migrations and generated public schemas have no changes in that delta. There are additive offline contracts, a focused frontend response-handler change and explicit synthetic model resources. The CSV in the delta is an authored fictional input. Results are aggregate metrics, source identities or explicit fictional outputs. No real source archives, restricted trained weights or identified patient observations were selected for distribution. A digest match establishes the identity of supplied bytes; separate authorization establishes rights. Keep restricted datasets, real model weights and private input caches outside Git.

## Cycle 2 evidence review

| Area | Source inspected | Independent assessment |
| --- | --- | --- |
| Canonical visibility | synthetic_forecast/canonical.py and persistence.py | Fresh capture binds the scoped committed view, allowed readings, digests and audit. An arbitrary historical export does not prove what was visible at issue time. |
| Evidence export | synthetic_forecast/persistence.py and capture_receipt.py | Stored membership, artifact and result digest are checked. Export rechecks consent, scope and source approval. The receipt verifier checks effective lead against separate custody evidence. |
| Outcome selection | prospective.py, opportunities.py and the advanced dry run | Scheduled exact targets, available revisions, missing opportunities and withdrawals receive explicit handling. The synthetic export itself declares outcomes unassessed. |
| Candidate and baseline | personalization_store.py and personalization_lifecycle.py | Distinct pinned profiles and member windows support fixture reproduction. The current journal evaluation records synthetic reproduction; independent observed outcomes and a paired clinical-effect report are still open. |
| Reviewer authorization | personalization_store.py | Registration, evaluation, independent review, activation, monitoring and rollback enforce roles and states. Disjoint observers/custodians still require governance. |
| Protocol and scenario | research_protocols.py and tests/integration/test_personalization_journal.py | Per-protocol evidence and blocked numerical outputs are preserved. A single authorized end-to-end outcome-to-review transition remains an application integration dependency. |

The advanced work adds no database table, serving route, release flag or journal transition. Run the foundation, research and memory jobs; the service runner exercises database permissions, migration/downgrade, scoped concurrency, persistence, audit and graph behavior. Synthetic fault evidence and test names are recorded in the system report.

## Security and artifact integrity

Application source review covered authentication, scope-filtered object access, current consent and source locks, audit-before-release, expiry, and reviewer separation. Vision uses bounded reads, content checks, isolated workers and sanitized error responses. Defense checks remain project-local, with authored fixtures and the repository’s own disposable service regressions. These results apply to the tested paths and configuration. An independent production security assessment, credentials/identity configuration, infrastructure limits and deployment review remain outside this research release.

Filelock 4.2.6 appeared in the optional ML dependency tree with 30 advisories at PR #4. The compatible refresh to 4.4.1 cleared the locked Python audit (82 audited packages). On the web side, the previous seven moderate entries traced to the lint dependency chain through minimatch. npm resolved the typescript-eslint family to 8.75.0 and its nested minimatch to 11.0.12 without changing direct dependency declarations. The refreshed lock audit reported zero findings. Audit results describe advisories known when checked. The inventory retains the dependency versions and npm integrity fields. [Previous qualification](../../README.md)

One offline model-loading path hashed a file and then reopened its path for inference. The revised paths deserialize the verified byte buffer. Neural arrays use NPZ with pickle disabled. The pinned analogue report is verified at the same read that selects weights. Both positive loading checks and digest rejection are exercised. The actual frozen synthetic probe produced the same values, horizon order, warnings and feature lineage after this change. Archives and report digests still require trusted provenance before use. Existing Actions workflows use read-only repository contents, ephemeral service credentials and synthetic test payloads. Action version tags remain an upstream supply-chain dependency. Only aggregate benchmark measurements are retained from services.
