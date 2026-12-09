# Independent metabolic research qualification

**Integration decision.** The engineering candidate can be reviewed against Prasanna’s published Cycle 2 base `4a9a73a46b2a2828d4dc791494f5144754026094`. Retain the frozen five-minute model and the locked personalization profile for offline work. The variability-based interval improved Bristol coverage but missed its target. Long-horizon point forecasts missed most low outcomes. The candidate adds no clinical release, dose, alert or database migration.

## Research evidence and acceptance

| Assignment | Status | Evidence and finding |
| --- | --- | --- |
| A. Synchronized workspace | PASS | The branch starts at the newer Cycle 2 commit. Three intervening changes cover governed export, report provenance and meal timestamps. The research packages come from Archit’s `dc290f68`. The existing V2 Phase 05 store, evaluator and journal are preserved. |
| B. Artifact inventory | PASS | Seven model families across pooled and three external-cohort runs. All 108 recorded references matched 76 distinct local model files. These checks establish identity against the archived manifests. [Inventory](forecast/results/artifacts.json) |
| C. Frozen reproduction | PASS for accessible retrospective runs | [Forecast results](forecast/results) include Manchester, Bristol, D1NAMO, Shanghai and Dutch results. [Personalization results](personalization/results) include locked Manchester and Bristol replay. |
| D. Cadence | PASS for offline comparison | Native fifteen-minute ridge beat persistence at all horizons on Shanghai, Dutch Abbott and the 9,016 eligible Bristol windows. Native prediction intervals failed to qualify on Bristol. Five-minute serving and native research have separate feature contracts. [Forecast card](forecast/MODEL_CARD.md) |
| E. Forecast candidate | PASS for experiment, promotion failed | Prespecified 50:50 shrinkage improved some D1NAMO horizons and worsened every Bristol horizon. [Frozen comparison protocol](forecast/EXPERIMENT.md) |
| F. Uncertainty | PASS for experiment, coverage gate failed | Calibration used Manchester participants only. Bristol remained below nominal at all four horizons. [Results and figure](forecast/MODEL_CARD.md) |
| G. Personalization | PASS for retrospective evaluation | The locked profile reduced 120-minute MAE from 32.90 to 32.27 in Manchester and 38.21 to 37.74 in Bristol. The new stability rule lost to the locked profile in Manchester. [Personalization card](personalization/MODEL_CARD.md) |
| H. Memory comparison and review infrastructure | PASS for synthetic qualification | Frozen profiles and offline alternatives were compared on 48 held-out fictional queries. Context improved contextual nDCG@3 from .469 to .585 but reduced nutrition-only relevance. Blinded independent judgments are pending. [Methods, results and reviewer instructions](memory/README.md) |
| I. Prospective evaluation tooling | PASS for synthetic dry runs | Preserves the scheduled denominator, tests omitted difficult opportunities, delayed evidence and withdrawal, verifies separately pinned receipts and measures effective lead. [Shadow protocol](forecast/SHADOW_PROTOCOL.md) |
| J. Evaluation handoff | PASS for offline fixture | A separate verifier checks pinned report and artifact, completeness and paired-MAE criterion. Negative synthetic cases cover missing, mismatched and unsuccessful evidence. Binding real independent outcomes and reviewer decisions in the authorized journal is open. [Verifier](personalization/offline_evidence.py) |
| K. Safety evaluation | PASS for analysis, alert suitability failed | In 590 issued Manchester windows with a low measured outcome at 120 minutes the locked point forecast identified zero. [Counts, bias, interval coverage and release limits](safety/MODEL_CARD.md) |
| L. Cycle 2 review | PASS for synthetic release slice | Reconciled the previous HTTP/Chrome tests with new glucose and meal revision pins. Tested forecast reproduction, domain abstention, permitted evidence fields and unavailable protocols. [Release tests](../../tests/test_phase08_release_qualification.py) |
| M. Windows qualification | BLOCKED for full real services | Python, research suites, web build, browser and fixture ONNX ran. Local Docker, a real approved ONNX candidate and symlink privilege were unavailable. Hosted service and Windows research outcomes are recorded separately in the delivery manifest. |
| N. Product and device evidence | PASS for evidence review | India product identities and regional Abbott evidence are documented. Product parameters and actual Libre/Libre 2 Plus format compatibility still require review. [Product worksheet](safety/india-product-evidence.json) · [Device matrix](safety/device-evidence.md) |
| O. Research reporting | PASS for retrospective and synthetic evidence | Horizon tables, participant spread, intervals, widths, release counts, figures and model cards are linked above. Previously inspected cohorts cannot supply a fresh, blinded confirmation. |
| P. Integration handoff | Verified outside the commit | The accompanying recovery manifest records the final commit, tree, ordered commits, restoration, test evidence and exact-commit CI. |

## Compatibility and integration handoff

| Component | Authoritative implementation | Candidate contribution | Integration condition |
| --- | --- | --- | --- |
| Memory | V2 scoped committed events, snapshots, projections and locks | Research retrieval corpus, alternative rank comparisons and reviewer tools | Production ranking stays frozen until independent judgments support a change |
| Forecasting | V2 default-off synthetic forecast and export | Offline inference, source readers, aggregate comparisons, independent receipt verifier | Never substitute archived predictors for the application artifact. Review exact device, model, cadence and outcome custody first |
| Personalization | Versioned synthetic state transitions and reviewer authorization | Bounded retrospective offsets, stability test, local evidence grading | Offline evaluation cannot authorize journal activation |
| Safety and UI | Cycle 2 governed protocol report and audited workspace | Narrow output handling and regression checks, extreme-outcome assessment | Missing clinical/provenance requirements keep numerical output unavailable |
| Storage | Prasanna’s Alembic lineage, PostgreSQL/TimescaleDB, pgvector and Neo4j | Uses existing contracts and tests | No migration, historical snapshot rewrite or changes to the protected branches |

The application currently binds forecast input revisions, model digest, result and capture/export audits. Its database tests cover concurrent withdrawal, consent, expiry and scope. The evaluator verifies its own independent receipt and outcome log. An approved source of post-commit receipts, outcome revision custody and linkage of candidate and baseline to a journal transition remain integration work. Use the base application’s own [evidence acceptance report](../../docs/cycle2-evidence-acceptance.md) for its separate gates. Research tests exercise real model math on fictional data and retrospective cohorts. They cannot establish authorization to reuse a live export.

## Reproduction and branch review

Start with the base above and review the ordered commits in the recovery manifest or draft PR. Inspect the existing synthetic application patch separately from the offline module import, evidence reports and CI configuration. The original historical API and migrations are outside the candidate. Restricted weights and real records stay local. A clean checkout can run the synthetic tests with the standard lock and the research dependencies pinned in [the research workflow](../../.github/workflows/independent-research.yml). The Git bundle plus checksummed reader scripts in the handoff provide the reproducible source; licensed datasets and weights must come from an authorized custodian.

From the checkout root, use Python 3.12. Set `PYTHONPATH` to the absolute checkout paths for `phases/phase-06-forecasting/src`, `phases/phase-07-personalization`, `phases/phase-08-safety`, `phases/phase-05-memory/src`, `apps/api/src` and `services/vision/src`, using the platform separator. This also scopes subprocesses to the inspected application. Use new output paths outside Git. The four commands below use shell variables for the governed inputs.

```sh
python phases/research_qualification/forecast/inventory_frozen_models.py --results "$MODELS" --output "$OUT/artifacts.json"
python phases/research_qualification/forecast/compare.py --cache "$FROZEN_CACHE" --native "$NATIVE_RIDGE" --shanghai "$SHANGHAI" --dutch "$DUTCH_ABBOTT" --archived-tools "$HANDOFF/replay-readers" --output "$OUT/comparison.json"
python phases/research_qualification/personalization/stability_study.py --source "$UOM" --history "$MODELS/history-v4/pooled" --analogues "$MODELS/analogues-v5/pooled" --profile "$MODELS/phase07-release/pooled-inference.json" --output "$OUT/stability.json"
python phases/research_qualification/forecast/inference_probe.py --history "$MODELS/history-v4/pooled" --analogues "$MODELS/analogues-v5/pooled" --output "$OUT/synthetic-inference.json"
```

The comparison pins the Manchester/Bristol/D1NAMO input cache, native model and source files. The handoff includes its generating scripts. The Manchester replay and extraction of the four-cohort comparison both matched the archived aggregate outputs on rerun. The plotting utility uses optional Matplotlib to render the aggregate JSON. See the [memory evaluation](memory/README.md) for generating the blinded packet. Run the broader unit and offline checks with `python -m pytest -q --ignore=tests/integration tests phases/phase-05-memory/tests phases/phase-06-forecasting/tests phases/phase-07-personalization/tests phases/phase-08-safety/tests phases/research_qualification`. Use the project’s own `scripts/run_database_tests.py` and `scripts/run_memory_tests.py` with disposable Docker services.

## Windows and milestone disposition

Windows used Python 3.12.14, uv 0.13.6, Node 24.22.3 and ONNX Runtime 1.31.1. Restored both lockfiles. The combined suite passed 375 tests, with one OS-privilege skip and one opt-in browser skip. The separate Chrome release run passed all 14 checks including that browser case. Frontend lint, typecheck, 40 web tests and production build passed. Strict mypy, Ruff, contract generation, offline forecast and personalization CLIs, and synthetic prospective CLI at both cadences passed. The browser exercised the rendered UI against captured synthetic HTTP output. Full local database-backed Chrome and authorized food-model inference still require the appropriate services and model bundle.

The dependency audits returned seven moderate npm findings and 30 advisories against filelock 4.2.6 in the Python lock audit. Review advisory applicability and lockfile upgrades with the application owner before any deployment.

Milestone E has offline model and retrieval evidence ready for review. Milestone F has an experimentally supported reason to withhold alerts and clinical simulations. Milestone G still requires governed end-to-end outcome and journal integration. Milestone H can use these retrospective tables and synthetic regressions now. Blinded relevance judgments, independent prospective data, representative device qualification, retention decisions and clinical validation remain open.
