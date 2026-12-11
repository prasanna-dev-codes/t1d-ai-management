# Integrated system qualification

## Windows

On the clean Windows checkout of `df7c4dc3bc8dce7601b82f6c7112353a1371d41c`, the non-service Python regression suite passed 375 tests, failed 0 and skipped 2 in 25.18 seconds. The frontend passed all 40 tests in six files, plus lint, TypeScript checks and the production build. The checkout used Windows 11 build 26300 on Intel x64, 16 logical CPUs, 23.4 GiB RAM, Python 3.12.14, uv 0.13.6, Node 24.22.3, frozen package locks and the pinned scikit-learn, SciPy and XGBoost research overlay. Five additional benchmark regression tests passed on the implementation in `4cda582`. Aggregate recovery and SQL timing results below are from separately identified Linux service runs.

| Check | Windows result and remaining requirement |
| --- | --- |
| Forecast inference, frozen artifact reproduction, staged personalization, memory and research CLI | Covered by the non-service regressions. Verified both checked-out content-addressed forecast JSON copies independently with SHA-256 `bb37755674b5bf201c7013cc71328bbc92e0b26d28bccc79385d36d8ea67c800`. Both have LF in Git and on Windows. A fresh checkout on macOS remains outstanding. |
| Native ONNX Runtime, process timeout and cleanup, corrupt or missing artifact | Synthetic ONNX fixture and supervisor tests passed. Native output matched expected values and altered artifact bytes were rejected. Named food-candidate model and input were unavailable. The owner must supply the approved local candidate bundle and approved research JPEG into `T1D_CANDIDATE_TEST_BUNDLE` and `T1D_CANDIDATE_RESEARCH_JPEG` to measure that model. |
| Chrome | One optional Python browser test skipped. Chrome 158.0.8127.108 and Playwright were present. Automatic approval review rejected both the background and foreground loopback frontend launches with “blocked by policy”. For a fresh Windows run, start the built web app on localhost in an owner-operated terminal, then set `T1D_PHASE08_ORIGIN` to that origin, `T1D_PHASE08_DRIVER` to the local Playwright module and `T1D_PHASE08_CHROME` to the installed Chrome executable. Run `pytest -q tests/test_phase08_release_qualification.py -k browser`. |
| NTFS symlink | Exactly one test skipped upon Windows error 1314. Run `pytest -q tests/test_vision_core.py -k artifact_symlink` under an owner-approved account with the existing create-symbolic-link right. |
| PostgreSQL/TimescaleDB, pgvector, Neo4j, migrations and persistent forecast export/replay | Both disposable Windows runners stopped at container startup with `FileNotFoundError`. The Docker CLI, engine and installed WSL distribution were absent. On a Windows host with an owner-approved running Linux-container Docker engine, run `python scripts/run_memory_tests.py`. This also invokes the PostgreSQL suite. |

The [reproduction instructions](../REPRODUCE.md) give the dependency and regression commands. Use a temporary directory and a new output path for each trial. The synthetic Windows workload passed with paths containing a drive prefix, and the regression suite exercised temporary artifacts and worker-process cleanup. A local Docker, licensed model, macOS or current-head Windows Chrome result needs a run in that environment.

## Service performance

The first successful [synthetic memory CI run](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48325659825) measured commit `4f6e84a03b20dc26d1b6c9551f2885745b0ea930`. It used four logical CPUs, 15.6 GiB RAM, Linux x86-64, Python 3.12.16, SQLAlchemy 2.0.55, TimescaleDB 2.29.0 on PostgreSQL 17 with pgvector, and Neo4j 5.26.0. The application methods use disposable services and canonical synthetic fixtures with current authorization and the required audits. Each median below uses only calls that returned. Domain unavailability may also be returned as a structured response. Exceptions and their timing have separate entries in the [aggregate observations](results/services-linux.json).

| Method | Calls | Median ms | Median SQL statements |
| --- | ---: | ---: | ---: |
| CGM preview / commit | 7 / 5 | 12.91 / 79.65 | 8 / 36 |
| Canonical history / meal confirmation | 14 / 6 | 21.91 / 83.90 | 10 / 43 |
| Memory projection rebuild | 41 | 102.59 | 50 |
| Structured / vector / hybrid retrieval | 5 / 4 / 3 | 166.28 / 168.73 / 819.39 | 72 / 73 / 73 |
| Forecast capture / replay / evidence export | 5 / 7 / 1 | 59.20 / 25.39 / 30.25 | 32 / 16 / 18 |
| Pinned artifact reproduction | 23 | 0.65 | 0 |
| Personalization journal / research report | 6 / 1 | 30.14 / 71.80 | 15 / 43 |

The JSON includes first-observed and subsequent-call latency, process CPU, process RSS at return, SQL counts and calls per second of measured work. These throughputs describe serial work, and nested method times can overlap. First-observed latency includes effects of the fixture and does not measure empty OS or database caches. Only projection rebuild and artifact reproduction support p95 here (627.46 and 0.76 ms respectively). No service sample supports p99. CPU and memory measurements cover the client process. Container RSS, HTTP/network time, sustained concurrent throughput and production capacity remain unmeasured.

One meal plus 25 CGM readings required 26 statements for canonical assembly. Twenty-four meals plus 600 readings required 28. Audit rows grew by 26 and 624 respectively. Database size grew by 475,136 and 2,146,304 bytes. Allocated audit-relation growth was 0 and 229,376 bytes respectively. PostgreSQL can fit new audit rows in previously allocated pages. These figures come from separate fixtures. The instrumented query-plan probe uses a scoped, time-ordered revision lookup and records only plan node types and index names.

## History scaling

The [Windows measurements](results/scaling-windows.json) exercise the application algorithms with five-minute synthetic CGM readings, one target meal per day and one meal per day from a second participant. Each ranking uses the last target meal as the query and prior target meals as candidates. Vector and graph rank components use precomputed similarity inputs. Database retrieval and graph transport are included only in the service table above.

| History | Target readings | Scoped selection ms | Episode rebuild ms | Hybrid rank ms | Manifest preparation ms | RSS after rebuild MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 day | 288 | 0.31 | 0.75 | 0.001 | 5.88 | 78.3 |
| 7 days | 2,016 | 1.81 | 7.97 | 0.09 | 33.30 | 82.5 |
| 30 days | 8,640 | 8.19 | 29.23 | 0.47 | withheld | 96.0 |
| 90 days | 25,920 | 28.05 | 76.17 | 1.36 | withheld | 126.9 |
| 365 days | 105,120 | 124.19 | 314.56 | 6.00 | withheld | 270.8 |

Latency columns use warm medians. Each size uses one first call and three repeated calls for history selection, rebuilding and capture preparation, and twenty repeats for ranking, parser and artifact reproduction. RSS is a process-wide observation at return, so temporary peak allocation can be higher. The locked canonical adapter permits 5,000 eligible rows per kind. At five-minute cadence, a complete CGM stream can cross that limit after roughly 17.4 days. A regression exercises the real adapter’s lookahead and verifies that it withholds the result on overflow. Longer rows measure algorithms on authored in-memory history. Large-history service capture, full-calendar report cost and audit-storage growth beyond the measured database fixtures remain unqualified.

**Optimization priorities.** Compare query and graph round trips on repeated, identical hybrid vs. structured requests before changing the ranking code. Only three returned hybrid calls were timed, across distinct fixtures. For long histories, evaluate a time-bounded projection with indexed retrieval of the predecessor, corrections, withdrawals and late commitments needed for exact point-in-time semantics. Use the existing full-history path on small fixtures as the reference and verify pinned replay and membership before claiming the optimization works.

## Failure and recovery evidence

| Fixture | Observed assertion |
| --- | --- |
| PostgreSQL transaction interruption before commit | A dropped disposable connection produced a 503. Zero CGM, revision, idempotency or outbox rows survived. Retry persisted one row in each table. A fresh SQLAlchemy pool and service replayed the original receipt. [Successful hosted test run](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48326834232) |
| Database read timeout and mandatory audit failure | The database timeout rollback test leaves the patient revision count at zero. Memory retrieval with an unavailable required audit withholds evidence. |
| Neo4j unavailable, stale vector projection | Existing real-service tests cover graph outage, source withdrawal and committed corrections invalidating the prior projection before rebuild. |
| Concurrent change or consent withdrawal, tampering and expiry | Snapshot tests exercise a committed correction/withdrawal during ranking, pinned-replay validity, expired or revoked access, changed vector evidence, and atomic snapshot insert failure. |
| Model worker deadline, missing/corrupt artifact and invalid output | Synthetic engineering and worker-boundary regressions enforce unavailable outcomes and release the worker slot. No candidate food-model inference timing is claimed. |
| Whole application process restart | `service_recovery.py` contains a separate test that starts two independent Python processes. Each creates the full ASGI test app, submits the same synthetic CGM event, then exits. It asserts identical receipts and exactly one durable row of each kind. A database-container crash/restart is a separate experiment. |

## Running the measurements

Run from the repository root after restoring the Python workspace packages from the lockfile. With the Python source paths described in the reproduction guide, `python phases/research_qualification/advanced/system/history_scaling.py NEW_OUTPUT.json` generates the authored history measurements. The script refuses to overwrite an existing result. For the database benchmark, run the exact command in [the memory workflow](../../../../.github/workflows/memory.yml) with the system directory on `PYTHONPATH` and `T1D_SERVICE_BENCHMARK` set to a new writable JSON path. The service runner creates random scoped databases and ephemeral containers. Run `pytest -q phases/research_qualification/advanced/system/test_service_metrics.py phases/research_qualification/advanced/system/test_system_scaling.py` for the measurement and history-boundary regressions.
