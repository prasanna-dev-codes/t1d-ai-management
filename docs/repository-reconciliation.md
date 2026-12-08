# Repository reconciliation

Audit date 2026-12-07. See the [roadmap](roadmap-v2.md) for proposed gates and the [integration plan](integration-plan.md) for sequencing.

## Repository evidence

Local HEAD, local `origin/main`, and GitHub `main` matched at `2051fe7e3de22ac895dd252cf526877967f7e5e5`. GitHub `workstream/archit-phases-05-08` was `3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa`, 17 ahead and zero behind, with main as merge base. The workstream had no local tracking ref. Remote tips were read with `git ls-remote`; GitHub compare and files at the pinned tip supplied the branch evidence. [Pinned comparison](https://github.com/prasanna-dev-codes/t1d-ai-management/compare/2051fe7e3de22ac895dd252cf526877967f7e5e5...3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa)

## Phase audit

- **00 — Documentation baseline delivered.** Architecture, requirements, contracts, risk and temporal integrity documents exist. V2 approval is pending. [Phase 00 review](phase-00-review.md)
- **01 — Foundation engineering delivered.** Health, fail-closed auth boundary, web connectivity and optional local stores. Review records hosted 38 backend and 14 frontend tests. Production identity remains open. [Phase 01 review](phase-01-review.md)
- **02 — Scoped synthetic data engineering delivered.** Canonical event schemas, revision registry, scoped ingestion, RLS, Timescale CGM and unused vector capability. Review records 62 backend, 29 disposable DB and 14 frontend tests. External adapters and real-data governance remain open. [Phase 02 review](phase-02-review.md)
- **03 — Partial on main plus local pilot.** Ephemeral vision API/UI, image bounds, grouped split tooling, metrics, and artifact checks. The earlier hosted checkpoint records 106 backend, 40 DB and 32 frontend tests. No locally verified trained food model, empirical confidence, detection, segmentation or serving handoff. [Phase 03 review](phase-03-review.md)
- **04 — Product workflow missing.** Phase 02 stores meal/component/nutrient revisions and supports synthetic fixtures. No measured portion pipeline, reference mapping or connected human correction UI. Branch downstream demos use confirmed fixtures. [Data model](data-model.md)
- **05 — Workstream engineering and synthetic evidence.** Episode assembly, ranking, exact scoped pgvector search, derived Neo4j projection, canonical rechecks and tombstones. Branch includes migration 0003, memory HTTP and integration/benchmark tests. Review records disposable DB/graph and hosted evidence at earlier checkpoints. Synthetic food-overlap judgments and Python-only speedups leave real relevance and store latency open. [Branch review](https://github.com/prasanna-dev-codes/t1d-ai-management/blob/3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa/docs/phase-05-review.md)
- **06 — Workstream engineering plus retrospective evidence.** Scoped synthetic serving, artifact verification, causal windows and external cohort research runners. Branch review records hosted service checks for earlier commits. Independently qualified live availability, cadence transfer, interval policy and governed serving artifacts remain open. [Branch review](https://github.com/prasanna-dev-codes/t1d-ai-management/blob/3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa/docs/phase-06-review.md)
- **07 — Workstream offline research.** Fixed and rolling residual corrections, context variants, personal interval widths, canonical meal evidence and cold-start fallback. Locked UOM comparison supports modest longer-horizon gains under retrospective conditions. No live adaptation, validated physiology or setting updates. [Independent validation](https://github.com/prasanna-dev-codes/t1d-ai-management/blob/3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa/phases/phase-07-personalization/INDEPENDENT_VALIDATION.md)
- **08 — Workstream safety slice.** Final output gate and fixture-backed HTTP/demo regressions exercise malformed outputs, stale data, scope/revocation, changed input and audit failures. Report records 21 dedicated tests and remaining real-store qualification. Clinical simulation deferred without independent protocol approval. [Regression report](https://github.com/prasanna-dev-codes/t1d-ai-management/blob/3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa/phases/phase-08-safety/REGRESSION_REPORT.md)
- **09 — Partial UI infrastructure.** Connectivity and vision tester only. Integrated onboarding, confirmed meals/context, uncertainty and reviewer workflows missing.
- **10 — Partial development infrastructure.** Local Compose, CI and disposable test workflows exist. Integrated operations, recovery, threat model and deployment authorization remain open.
- **11 — Partial research evidence.** Forecast and adaptation reports exist on workstream; vision evaluation plans on main. Final independently reviewed cross-tier report and locked reproducibility package missing.

## Preserved local Phase 03 inventory

- `README.md` and `.DS_Store` were already modified.
- `pilot.py` implements scoped MobileNet head training, identity-bound resume, atomic checkpoints and engineering export. `pilot_budget.py` implements a persistent reservation ledger and watchdog. `tests/test_pilot_training.py` and `tests/test_pilot_budget.py` cover resume, integrity, synthetic parity, serving refusal and budget failure. The earlier local review records ten focused passes.
- `ml/notebooks/phase03-kaggle-cpu-preflight.ipynb` is an unexecuted cloud preflight notebook. `ml/experiments/vision/commons-pilot40.proposed.json` and `scripts/audit_commons_pilot.py` support bounded source review.
- `docs/evidence/` contains two source audit JSONs and one visual-review JSON. The review records 32 decoded previews and 14 provisional candidates requiring independent adjudication. Rate limiting and uneven class support block this pilot cohort. The Commons pilot is distinct from Khana.

## Documentation drift

`AGENTS.md` still names Phase 01 in its authorization section while the roadmap records scoped Phase 03 authorization. The full Phase 03 review contains older sections describing pending trainer work and later dated local software evidence. The architecture and roadmap describe the main baseline and cannot be used as a workstream inventory. The workstream README, architecture, SRS, ADR index, and handoff use branch-specific assumptions. Reconcile these under explicit owner approval using the pinned sources and the proposed V2 files. Later implementation permission cannot be inferred from branch history.

## Closure qualification and authorization

Exact-tip workflow results and their scope are recorded in [research validation](research-validation-plan.md). Historical workstream fixture-based Phase 08 regressions and an exact-tip real-service job are separate evidence. The job does not alone prove the full Phase 08 workflow ran against real stores. Request a dated owner decision reconciling the Phase 01 authorization paragraph in AGENTS.md with later recorded Phase 02/03 decisions and explicitly listing enabled scope, exclusions and progression authority. AGENTS.md remains untouched.
