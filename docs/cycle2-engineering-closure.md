# Cycle 2 engineering closure checkpoint

## Scope and source reconciliation

The application baseline was `02192541108b1619d2d493f57bd6122708487061`
(tree `3c3dfd6dfa538c1cdea2df2d6003c81d2ac038d2`). All three exact-baseline
hosted runs succeeded. The governing requirements, V2 architecture and roadmap,
shared contracts, decision register, feature gaps, integration and validation
plans, and Milestone D specification retain their adopted authority.

- **Phase 05** `c07c1e7cd54f4093df6f67c10fc1fee86153223f`. Its eight
  workstream commits cover committed replay, latency, V2 meal and CGM
  eligibility, typed extension membership and backward-compatible source
  binding. The application has its own qualified integration of the snapshot
  behavior, with scoped locks and pinned revisions. Reapplying the branch
  directly would duplicate edits to shared contracts and snapshot release.
- **Phase 06 prospective** `e2b74c808c06dd36abe9b3c12de9a5866a32707c`.
  Imported Archit Malpure's standalone evaluator, CLI, tests, and minimal
  required observation and forecast point contracts. The component is
  discoverable by the root Python suite. It does not share the serving model's
  versions or its API. See [the evaluator notes](../phases/phase-06-forecasting/PROSPECTIVE_QUALIFICATION.md).
- **Divergent research tip** `3ca647c3d2b5c66bb60ed28f048e7b381ac5fefa`.
  Benchmark and interval research stays offline. The cadence changes target
  the separate forecasting package. Its Phase 05 API edits and Phase 07
  adaptation are not a drop-in replacement for the application's current lock
  sequence, five-minute serving contract, and immutable journal. Numerical
  research results have no activation effect.

## Traceability

- **V2-01, D01** · Synthetic-only qualification. The Milestone D CGM API
  and `memory_store` supply committed, latest-known observations. The Chrome
  workflow exercises historical import and measurement time. The separate
  evaluator tests cadence, conflicts, corrected revisions, and late outcomes.
  Product and region coverage and authorized Abbott live access remain external.
- **V2-02, D02** · Synthetic-only qualification. `milestone_d/contracts.py`,
  `memory_extension_evidence.py` and the context tests distinguish reported
  delivery, observed delivery, basal intervals, and intent with exact source
  and product revisions. Unknown amount remains unavailable. Market catalogue
  and device evidence remain external.
- **V2-03, D02** · Synthetic-only qualification. The Milestone D setting
  resolver checks effective validity and review state. Context capture rejects
  arbitrary historical visibility. Historical approved setting binding and
  clinical parameter review remain outstanding.
- **V2-04, D01** · Synthetic-only qualification. The canonical meal API
  binds measured portions and reviewed nutrient references and preserves
  corrections. Phase 05 checks pinned replay and current authorization.
  The report excludes conflicting glucose instants, and protocol assessment
  requires a confirmed, nonquarantined meal with weighing evidence.
  Representative model accuracy and response learning remain research gates.
- **V2-05, D01** · Synthetic-only qualification. Typed context captures
  exact event/source revisions and distinguishes partial observations. Broader
  feature-level units, derivation, completeness and quality mapping remain
  open. The qualified forecast input schema retains its existing version.
- **V2-06, D03/D04** · Synthetic-only qualification. The authorized workspace
  and generated contracts use current scope, consent and source checks, and
  audited report release. Enrollment usability and actual Windows browser
  and real-service qualification remain open.
- **V2-07, D05** · Clinical approval required. The audited report returns four
  stable unavailable assessments. Exact per-protocol setting bindings,
  evidence provenance and uncertainty remain incomplete. No numerical model
  or treatment capability is enabled.
- **D01/D05, prospective qualification and personalization** · Synthetic-only
  qualification. Offline scoring reports scheduled opportunities, abstention,
  participant-balanced coverage and lead time from receipt. It cannot attest
  canonical committed visibility or reproduce outputs from a pinned artifact.
  The journal stores staged fixture transitions; independent evaluation binding
  is pending. Expired manifests block protected access. Long-running monitoring
  needs a separately approved evidence custody and retention design.

## Reproduce the available synthetic workflow

From the repository root use Python 3.12, Node 24, the locked project environment
and a disposable Docker daemon. Run `uv sync --frozen --all-packages` and
`npm ci`. The images are pinned in `scripts/run_database_tests.py` and
`scripts/run_memory_tests.py`.

For local Chrome, set `T1D_BROWSER_WEB` to the disposable checkout beneath
`/private/tmp`, `T1D_BROWSER_CHROME` to a local Chrome executable, and
`T1D_BROWSER_DRIVER` to the full path to the installed Playwright Core `index.mjs` file. To exercise
vision, set `T1D_CANDIDATE_TEST_BUNDLE`, `T1D_CANDIDATE_RESEARCH_JPEG` and
`T1D_CANDIDATE_UNMAPPED_JPEG` to authorized local qualification artifacts.
The tests construct synthetic principals and scope and manage services.
Run `uv run --frozen --no-sync python scripts/run_memory_tests.py -q`.

The Chrome test covers import, the gated candidate when available, measured
meal entry, memory, synthetic forecast capture/replay, journal registration
and report readback. Service tests exercise consent, source withdrawal,
multiple principals and lifecycle transitions, audit rollback, revision
conflicts, and migration permissions. The suite is a collection of linked
checks. A single continuous run with all 21 requested steps and one evidence
lineage remains outstanding.

## Readiness and remaining work

The application and synthetic engine are qualified in slices. Milestone E
offline-to-serving engineering and Milestone F research integration both
remain open. Milestone G entry is blocked by the incomplete full-system
workflow and unbound evaluation evidence. No new migration is required for
this checkpoint. The schema head remains `0009_personalization_journal`.

1. **Engineering.** Complete feature-specific eligibility and non-numerical
   evidence contracts; extend the browser and service scenario to exercise one
   auditable lineage through correction, independent lifecycle and withdrawal.
2. **Independent model evaluation.** Build an authorized export and replay
   binding for the pinned artifact, profile, preprocessing and feature versions.
   Prove forecast reproduction separately from observed outcomes and review
   matched and unmatched opportunities for bias.
3. **External access and research judgments.** Resolve representative data and
   model rights, authorized Abbott variants, receipt custody, outcome
   independence, and prespecified cohort and subgroup criteria.
4. **Governance and clinical expertise.** Approve evidence custody for long-running
   monitoring and review any investigational clinical protocols independently.
   Production governance, deployment and clinical qualification remain open.
5. **Environment.** Qualify Docker-backed migration, graph, browser/ONNX and the
   documented offline CLI invocation on Windows with the same locked versions.
