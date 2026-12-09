# Cycle 2 engineering closure evidence

## Baseline and integration boundary

Starting commit `4a9a73a46b2a2828d4dc791494f5144754026094` and tree
`6b19880e56c756d77feacde06cf79edcb6777745` passed their three hosted checks.
The existing [evidence acceptance record](cycle2-evidence-acceptance.md) and
[engineering closure checkpoint](cycle2-engineering-closure.md) retain their
historical scope. Verified the remote tips had not advanced. The focused
forecast response validator from Archit Malpure's
`8538bc0188d4df44f9163554e6a126cc3b0231df` is incorporated with attribution.
The Phase 05, Phase 06 prospective and other offline workstreams keep their
current published boundaries.

## Receipt and outcome binding

- The default-off paired route captures both profiles from one committed
  CGM input view, persists two existing-format manifests atomically, and
  preserves the model's nominal targets at input cutoff plus horizon.
  Legacy single capture and existing replay do not change.
- A distinct authorized custodian exports each pinned manifest and
  acknowledges the observed manifest digest in a new transaction. The
  service requires that custodian's matching export audit to be visible
  and checks the original capture audit, source locks, expiry and identity.
  The first database clock read after observing the committed export gives
  an upper bound on release completion. The receipt clock is separately
  recorded. The audit row creation time remains an insertion time.
- `synthetic-forecast-receipt-v1` freezes scope, forecast and artifact
  digests, profile, opportunity identity and caller-declared scheduled
  time, measurement anchor, input cutoff, audit event identities, observed
  committed release, and receipt time. Receipt deadline is three minutes
  after the declared opportunity and before the first model target. The
  schedule claim is an engineering input. It has no independent
  preregistration evidence.
- The online evaluator takes its first PostgreSQL MVCC view before reading
  outcomes. It selects latest-known scoped canonical revisions, rejects
  ambiguous closest readings, and uses a fixed ±150-second window around
  the actual model target. Eligible rows must have a measurement after both
  receipts and belong to the pinned source, source version and device stream.
  It freezes exact revisions, predecessor links, timing, quality, units and
  values, and reports unmatched opportunities. Independent outcome
  availability here means committed online synthetic evidence under a
  distinct evaluator. It does not mean independently measured human data.
- `online-synthetic-paired-outcome-v1` scores a single opportunity and
  requires four paired outcomes, candidate MAE strictly below the frozen
  persistence baseline, and at least 90 percent interval coverage. It
  reports MAE, RMSE, bias, coverage, width, and lead from the later receipt.
  It has no representative qualification claim. Existing multi-participant
  `phase06-cgm-shadow-v1` inputs, report digests and thresholds are preserved.
- The journal stores the report and its digest only on a new immutable
  revision. Reads and transitions recheck the frozen forecasts, receipts,
  outcome revision metadata, recomputed metrics, current access, expiry,
  and required audit. The submitter, custodian, evaluator and reviewer
  must be distinct. Missing, unsuccessful or expired results cannot
  authorize outcome activation. Existing reproduction-only fixture
  activation remains a separate transition and does not select a model.

The new receipt ledger is the single migration after
`0009_personalization_journal`. `0010_synthetic_forecast_receipts` uses forced
RLS, insert/select-only runtime grants, an immutable trigger, and the original
forecast expiry. Downgrade refuses to drop populated custody evidence.
The existing synthetic evidence retention and its separate physical cleanup
governance continue to apply. No new production policy was introduced.

## Canonical feature and protocol mapping

`canonical-research-eligibility-v1` is a descriptive read of the existing
scoped snapshot. The protected report binds its digest into each
non-numerical protocol assessment.

- **Glucose.** Canonical original unit, normalized mmol/L, source/revision,
  event/availability times and conversion method. Duplicate measurement
  instants, invalid observations and quarantine are explicitly ineligible.
  The existing accepted five-minute grid supplies cadence, freshness,
  continuity and qualified research trend. It leaves the forecast input
  contract unchanged.
- **Meals.** Canonical confirmed meal, exact measured grams and references,
  and immutable total carbohydrate, protein, fat and energy with the
  recorded calculation method. Drafts and quarantine are excluded.
  Legacy rows without weighing provenance and experimental estimates are
  explicitly distinguished. Previously confirmed nutrition is historical
  provenance and supplies no new catalogue approval.
- **Insulin.** Typed actual, observed and delivered basal evidence remains
  distinct from planned, programmed or cancelled intent. Product revision
  and quantity or rate remain separate, and absent amount never becomes
  zero. The existing extension release path rechecks source and product.
- **Context.** Scoped records preserve activity, sleep, stress, illness,
  weight and routine units or named scales. Partial observations do not yield
  durations. An extension ledger timestamp is reported separately from
  genuinely available clock evidence. Capture membership comes from the
  committed view.
- **Settings.** The resolver binds exact approved revision, reviewer,
  effective interval, approval provenance and ledger time when a named
  setting is requested in a committed read. No protocol setting vocabulary
  is approved for binding in the public synthetic report. Claimed
  historical profile visibility remains unavailable.
- **Protocols.** Active insulin, meal, correction and combined retain
  different input references and reason codes. Numerical outputs remain
  unavailable. Each assessment states whether approved protocol setting
  requirements are unavailable and links the protected report audit.

## Reproduce and verify the continuous slice

Follow [the existing real-service setup](cycle2-engineering-closure.md).
Run `uv run --frozen --no-sync python scripts/run_memory_tests.py -k 'milestone_d_browser or paired_receipts or context_capture'`.
The actual Chrome scenario uses one synthetic patient and study and four
scoped actors. It traverses the existing import, meal correction, retrieval,
forecast and reporting paths, then checks paired capture, independent
custody, candidate registration, early evaluation denial and post-withdrawal
denial. The verifier checks forecast and receipt digests, audit identities
and actors, persisted candidate linkage, and withdrawal. It writes
`scenario-evidence.json` in the test's temporary directory.

This is an online **pending-outcome** scenario. The forecast has actual
30/60/90/120-minute targets. No receipt is backdated and no fixture
substitutes for a measured outcome in the online path. Authored unit
fixtures separately cover scoring success, underperformance, missing
outcomes, poor coverage and incorrect target alignment.

## Acceptance register

- **A — PASS for supported canonical mappings.** `feature_eligibility.py`
  and the audited report provide explicit eligibility, uncertainty and
  unsupported states. `test_context_capture.py` exercises typed context,
  unknown delivery, measured portions and reviewed nutrients. Historical
  setting and extension availability are explicit limitations.
- **B — PASS.** Governed export provenance is preserved and both paired
  releases are verified against persisted audit and manifest rows in Chrome.
- **C — PASS.** Both profiles reproduce the exact recorded result digest.
- **D — BLOCKED for end-to-end acceptance.** Receipts, online outcome
  selection and binding are implemented. The live test verifies receipt
  custody and the pending window. Complete a supervised disposable run
  through the last real target and verify the persisted online report.
- **E — BLOCKED for end-to-end acceptance.** The journal enforces separate
  fixture and outcome transitions, and the real-service scenarios deny
  premature claims. Exercise the qualified positive transition using the
  completed online report and test withdrawal and expiry against that
  bound revision.
- **F — PASS for non-numerical infrastructure.** Shared feature provenance,
  capture digest, audit correlation, protocol-specific evidence and
  unavailable setting/uncertainty behavior are explicit. Clinical
  prerequisites need independent approval before a numerical result.
- **G — BLOCKED.** One audited scope reaches custody, registration and
  withdrawal. The completed online evaluation, independent approval,
  qualified activation, monitoring and rollback still need a continuous
  positive test.
- **H — BLOCKED.** The persisted pending-scenario evidence is verified.
  Extend it to completed outcome revisions and the resulting journal
  revisions once G is exercised.
- **I — Regression gate.** Refer to the exact-tip backend, frontend,
  migration, Chrome and ONNX test results.
- **J — Exact-tip publication gate.** Verify exact commit, tree, local
  qualification and hosted jobs in the recovery record.
- **K — PASS for classification.** Independent representative accuracy,
  model and dataset rights, study custody approval and clinical review
  remain separate from synthetic engineering. Production identity,
  retention and deployment require separate governance. Windows remains
  Archit's qualification scope.

Cycle 2 and both Milestones E and F remain open for engineering acceptance
on D, E, G and H. Milestone G entry remains NO-GO. Historical fixture-only
activation, independently observed synthetic outcomes, representative
validation, clinical use and production release have separate evidence gates.
