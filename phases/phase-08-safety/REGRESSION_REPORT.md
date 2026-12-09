# Phase 08 regression report

## V2 offline forecast release audit

The first V2 check starts from the qualified Phase 07 commit `8d2cb2a`.
The audit replays the pinned Manchester archive with the frozen model and profile,
passes each window through the same offline output function as Phase 07, and scores
only issued intervals against observed glucose. All four horizons are withheld together
if one interval has a nonpositive lower bound. The gate also rejects a nonfinite
computed bound before building a response. No clinical thresholds were fitted.

| Manchester track | Eligible windows | Issued | Withheld | Issued coverage at 30 / 60 / 90 / 120 minutes |
| --- | ---: | ---: | ---: | --- |
| Cold history | 2,331 | 2,331 | 0 | 91.8% / 91.7% / 86.5% / 87.1% |
| After the observation period | 28,355 | 28,350 | 5 | 88.7% / 88.9% / 89.4% / 89.9% |

Each of the nine participants with issued forecasts has equal weight in each track.
The denominators count eligible retrospective five-minute windows. Missing device
readings and windows excluded during feature construction are outside those totals.
Input availability uses the existing event-time replay assumption. Withholding
the five invalid warm forecasts still leaves coverage below the nominal 90% at
all four horizons. This audit tests the offline research output, with prospective
validation and V2 application qualification outstanding.

Reproduce with the Phase 07 research environment and the same source, pooled model
directories and profile used for the [Phase 07 qualification](../phase-07-personalization/OFFLINE_QUALIFICATION.md).

```powershell
& $python phases/phase-08-safety/audit_personalized_forecasts.py @inputs --output $newAuditReport
```

The Phase 08 suite now passes 29 tests. The combined Phases 05–08, forecast API and
offline inference suites pass 174 tests. Both counts include the new offline gate
regressions. Ruff and strict mypy passed on the Phase 08 and shared output code.

### Low and high outcome review

The second audit records counts for observed CGM below 70 and above 180 mg/dL.
It compares the issued point forecast to the later observation at each horizon.
These published categories are used only to score historical data. The release
decision never sees the outcome. [International consensus](https://pmc.ncbi.nlm.nih.gov/articles/PMC6973648/)

| Warm outcome | 30 min | 60 min | 90 min | 120 min |
| --- | ---: | ---: | ---: | ---: |
| Point forecast below 70 / issued outcomes below 70 | 57 / 544 | 6 / 561 | 1 / 572 | 0 / 590 |
| False-positive low point forecasts | 24 | 3 | 0 | 2 |
| Point forecast above 180 / issued outcomes above 180 | 3,955 / 5,013 | 2,983 / 4,965 | 2,147 / 4,932 | 1,577 / 4,919 |
| False-positive high point forecasts | 755 | 1,029 | 917 | 725 |

Two withheld windows had observed low glucose at 30 minutes and one had observed
high glucose at 120 minutes. The denominator counts forecast windows, with
overlap within people. These are neither distinct clinical episodes nor
alarm sensitivity per episode. Do not use the point model as a low-glucose
warning. A dedicated prospective risk detector would require separate endpoints,
reviewed thresholds, alert burden and independent validation.

## Cycle 2 application qualification and handoff

Archit's research base is `8d2cb2a652059ca97d20da288a434d5a773b6474`.
Prasanna's Cycle 2 base is `02192541108b1619d2d493f57bd6122708487061`.
The integration checkout uses its own packaged synthetic model. It does not
serve the Manchester research model.

| Check | Evidence and outcome |
| --- | --- |
| Actual V2 HTTP release path | Fresh, regularly spaced fictional readings with one out-of-domain horizon withheld the entire response. Empty, insufficient, stale and irregular readings gave distinct reasons. No abstention returned points or a manifest. |
| Access and evidence failures | Tests used the production route, preprocessing, inference, manifest preparation and abstention release. Scoped input and database I/O were synthetic fixtures. Authorization was checked again before release, and a failed audit or revoked authorization withheld output. Foreign records, missing model artifacts and unsupported profiles were also rejected. |
| Browser display | Real Chromium ran the actual V2 workspace. The test supplied the FastAPI abstention and an engine-derived positive control through intercepted browser requests. The positive control displayed four forecasts. The following abstention removed all four and the replay action. Six inconsistent responses were rejected. |
| Product, settings and consent | The existing V2 context capture separates delivered records from intent. Its database suite exercises unknown quantity, weighed meals, pending/revoked settings, withdrawn nutrient references, source locks and consent races. Four additional tests verified clinical protocols stay unavailable with fresh CGM and unresolved settings. One recorded injection alone cannot establish completeness of delivery history. |
| Engineering evidence | 14 new V2 tests including Chromium plus three existing readiness/lifecycle tests passed. All 40 frontend tests, TypeScript, changed-code lint and type checks passed. The full local V2 non-database suite had 210 passes and one unrelated Windows vision test failure because this account cannot create the fixture symlink. |
| Service-backed evidence | GitHub's backend, database and frontend jobs passed for the exact upstream Cycle 2 revision. This run exercised the new review patch locally with fixture-backed I/O. Run real-service CI on the merged patch during shared integration. The hosted workflow does not configure the optional Chrome test. [Upstream database job](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48303145181/job/148300470157) |

Two changes are prepared for Prasanna in `cycle2-phase08-review.patch` in the
handoff ZIP. A Git attribute pins the synthetic JSON artifact to LF so Windows
checkouts preserve its verified SHA-256. The browser now checks the requested
operation, manifest, complete horizon order, positive ordered bounds and the
empty abstention contract before displaying results. Neither change enables
a new feature by default.

**Closure decision.** The offline and synthetic research deliverables are
complete under the roadmap's explicit simulation deferral. Numerical active
insulin, meal, correction and combined simulations lack independent clinical
approval. The [review packet](CLINICAL_RESEARCH_REVIEW.md) documents four
proposals, India product evidence, prerequisites and exclusions. Clinical
release, live risk alerts and shared-branch integration remain open.

## Original synthetic qualification

The approved synthetic engineering scope exercises the safety gate on the
protected forecast route and in the local Phases 05–07 workflow. The
end-to-end HTTP test submits a confirmed meal revision through the production
meal route, retrieves historical evidence through the production memory route,
and obtains Phase 06 forecasts through the production forecast route. The
Phase 07 demo consumes the typed retrieval response and checks it against
the scoped canonical episode before including it. Tests use fictional
records and fixture-backed database I/O.

## Tested scenarios

| Scenario | Observed behavior |
| --- | --- |
| Confirmed meal, fresh CGM and completed personal history | Four horizons for the base, personalized and memory-assisted comparisons |
| Confirmed meal and fresh CGM with no personal history | Four baseline horizons with explicit cold status and missing history |
| Draft meal | Abstention before forecast display |
| Stale CGM | Abstention using the existing synthetic Phase 06 freshness rule |
| Memory dependency unavailable | Abstention and no forecast data |
| Foreign, late, or altered evidence | Evidence rejected before personalization |
| Late or foreign feedback | Same forecast and input fingerprint as the original cutoff |
| Corrupt, incomplete, or mis-timed model output | Final gate blocks the payload |
| Canonical readings change during inference | Protected request fails with a redacted unavailable response |
| Audit write fails | Forecast withheld |
| Retry after grant revocation | Scope rechecked and request denied before CGM access |
| Unapproved simulation request | Route unavailable |

All 21 dedicated Phase 08 tests passed. This exercise uses the same technical
five-minute freshness and cadence policy as the existing synthetic Phase 06
service. The final gate checks the output contract without introducing
clinical alert, intervention, or uncertainty-width thresholds.

## Paired workflow comparison

Eight fictional forecast cutoffs had complete results in all three arms.
Mean absolute error in mg/dL is shown to verify paired scoring, input
alignment, and traceability for future research comparisons.

| Method | 30 min | 60 min | 90 min | 120 min |
| --- | ---: | ---: | ---: | ---: |
| Phase 06 | 3.81 | 7.58 | 9.25 | 11.06 |
| Phase 07 | 3.80 | 7.42 | 9.07 | 11.20 |
| Phase 07 with retrieved meals | 4.02 | 7.79 | 9.46 | 11.19 |

These authored scenarios verify plumbing and abstention. The Phase 07
independent cohort evaluation remains the evidence for forecast quality
with observed CGM. [Phase 07 validation](../phase-07-personalization/INDEPENDENT_VALIDATION.md)

## Acceptance and residual work

- **SAFE-001, SAFE-002, SAFE-006, SAFE-007.** The forecast and demo return
  glucose, ranges, and research metadata. Simulation and treatment actuation
  are outside the exposed route set. Qualified review of any future insulin
  estimate is part of the deferred simulation protocol.
- **SAFE-003, SAFE-004.** Existing input/source checks and the final output
  gate are exercised through the protected route. The workflow checks
  evidence availability and identity. No-store responses, a retry
  after revocation, changed-input rejection and audit failure are covered.
  The current workflow is synchronous and has no result cache or worker.
- **SAFE-005, SAFE-008.** Outputs carry experimental and review-required
  flags, assumptions, missingness, interval bounds and lineage. Personalized
  synthetic demo intervals are illustrative. Previous domain-shift evidence
  shows the residual risk of undercoverage.
- **SAFE-009, SAFE-010.** Emergency copy and production privacy qualification
  remain part of the reviewed frontend and deployment work. The regression
  suite checks redacted service failures and scoped output handling.

### Hazard review

| Risk register entries | Phase 08 evidence | Remaining qualification |
| --- | --- | --- |
| R-001, R-002, R-003 | Confirmed synthetic meal revision, observed CGM freshness, explicit missing insulin and activity | Real source and context review |
| R-004 | Ordered intervals, exact horizons, cutoff-relative timestamps, published coverage limitations | Clinically reviewed applicability and uncertainty policy |
| R-005, R-007 | Scoped canonical reconstruction, foreign and late evidence probes, no-store response and retry reauthorization | Real-store, frontend and deployment verification |
| R-006, R-010 | Research-only output and review flags, simulation route probe and deferral | Independent qualified protocol review |
| R-008 | Artifact checksums, changed readings, malformed outputs and failed audit handling | Disposable real-store run on a host with Docker |
| R-009 | The demo consumes typed meal and retrieval data only | Vision and upload qualification remain in their existing scope |

### Clinical simulation deferral

The roadmap allows an explicit deferral when an independently approved
clinical protocol is absent. The deferral applies to simulation execution,
clinical definitions, insulin estimates and treatment review. To reopen it,
a qualified clinician must provide a versioned protocol, verified setting
requirements, uncertainty assumptions, reviewer roles and output restrictions.

### Verification record

- `python -m pytest -q phases/phase-08-safety/tests` passed all 21 tests.
- The focused Phase 05–08 suite plus forecast and memory API regressions
  passed all 137 tests.
- `python -m pytest -q --ignore=tests/integration` reported 256 passes
  and two existing Windows vision failures. The symlink test requires a
  Windows privilege and the supervision test fails during Windows pipe
  cleanup.
- Ruff lint and formatting, strict mypy, and shared contract verification
  passed.
- `python scripts/run_memory_tests.py --tb=short` could not start the
  disposable PostgreSQL/TimescaleDB/pgvector and Neo4j tests because the
  Docker executable was unavailable on this host.

See [the safety specification](../../docs/safety-and-privacy.md) for the
full risk register and clinical approval gates.
