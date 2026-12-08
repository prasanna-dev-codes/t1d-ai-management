# Cycle 1 authorized integration continuation

## What is connected

`/research/authorized` is a read-only view behind server-side `T1D_ENABLE_AUTHORIZED_RESEARCH_UI=1`. It defaults to 404. It reads existing V1 CGM, confirmed meal, insulin event and activity history for one study/patient through the existing API authorization boundary. The explicit session credential stays in browser memory only for the request, goes exclusively to the validated loopback API origin, and is cleared from the field on submission. All four current-scope reads must succeed before rendering. Authorization, invalid scope and dependency failures clear or withhold the result. The default API still denies access without an authorized authenticator. This change adds no authenticator or credential issuance.

The view orders visible evidence by occurrence/measurement time and displays recorded time separately. It uses one cutoff with a bounded first page per stream. These are legacy V1 history reads. The view does not claim a single committed cross-stream snapshot and it does not use the disabled Phase 05 candidate. Existing generated error types are reused, and the local projection validates the fields it displays against the current V1 history payload. Generated contracts, V1 meal writes and schema are unchanged. The existing `/research` workflow still uses synthetic mock data exclusively.

## Joint contract review

`tests/fixtures/cycle1-archit-integration-examples.json` is a machine-readable review fixture and vertical acceptance sequence. It follows Archit's recorded division of ownership and compatible concepts: preview without canonical writes, atomic commit of the explicit permitted subset, separated measurement and availability times, version-pinned product/plan/actual distinctions, unknown values, partial sleep, pending settings, scoped errors and a chronological timeline.

Example field labels and logical operations are proposals. Joint confirmation is still required for wire names, opaque identities, selection and duplicate semantics, approved Abbott product/export mapping, code registry, timeline pagination and consistency, and profile/product review data. No approved expanded API handoff was found in the supplied material. The proposed 0005 and 0006 migration reservations remain unimplemented. No guessed route is called.

## Test and release execution

- Linux or Mac with locked Python 3.12 and Node 24: run `uv sync --locked --all-packages`, `uv run --locked ruff check .`, `uv run --locked mypy`, `uv run --locked python scripts/export_contracts.py --check`, `uv run --locked pytest -q --ignore=tests/integration`, then `npm ci`, `npm run test:web`, `npm run typecheck`, `npm run lint` and `npm run build`. Use `uv run --locked python scripts/run_memory_tests.py -p no:cacheprovider --tb=short` for real disposable services.
- On an approved browser runner, set the existing `T1D_BROWSER_*` and authorized candidate fixture variables. The real Chrome fixture injects only test authentication and a synthetic canonical reading. It checks the default gate, bad credential, successful read by measurement time, foreign scope, audit failure and consent withdrawal. Do not send research fixtures to an unapproved runner.
- On Windows, record the exact checkout SHA and Python version. Run `uv run --locked pytest -q tests/test_vision_core.py -k "symlink or deadline or memory_guard"` with the normal runner permissions. Record the symlink privilege and process diagnostics if it fails. This is a prepared handoff and was not executed here.
- Hosted exact-SHA qualification still requires approved publication and privacy review. The foundation workflow covers the web adapter and fixtures through unfiltered CI. The memory workflow covers the changed integration tests. Keep release jobs tied to the exact candidate and report any browser skips. Dependency lock is unchanged.

## First complete vertical acceptance after handoff

Verify Archit's approved patch SHA-256, declared base and tree before applying to a recoverable isolated branch. Confirm the 0004 → 0005 → 0006 sequence with both owners before running upgrades. Replace only the approved logical operations with generated adapters, then exercise the fixture sequence in Chrome against the actual API and migrated disposable database. Assert zero canonical rows after preview, exact import retry behavior, measurement-time rendering, mixed-meal confirmation/correction, approved product selection, separated actual and planned delivery, profile and context revision lineage, canonical timeline, and denied reads after withdrawal and audit failure. Include V1 and Phase 05 regression gates.

## Executed results

168 backend tests, 78 full real-service tests including Chrome, and 40 frontend tests passed. An additional focused real PostgreSQL and Chrome rerun passed with the new required-audit failure case; 77 other integration cases were deselected in that focused command. Ruff, strict mypy, generated contracts, frontend typecheck/lint and the production build passed. The refreshed npm audit retained seven moderate development-toolchain findings and reported zero high or critical findings. Windows, approved hosted CI, and complete expanded browser-to-database workflow remain pending.
