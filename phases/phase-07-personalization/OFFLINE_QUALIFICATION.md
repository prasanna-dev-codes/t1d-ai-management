# Phase 07 offline research qualification

The locked Phase 07 profile can be evaluated and compared with Phase 06. It keeps the population forecast at 30 and 60 minutes. At 90 and 120 minutes it can adjust for past forecast errors from the same person, using only feedback available by the cutoff under the research replay assumptions. The history-only CLI also returns `point_changed_from_frozen_by_horizon`. A warm history with sparse feedback can return four unchanged forecasts.

## Decision

Retain the locked profile for offline research. Keep the population forecast as the comparison and fallback. Keep the existing review and activation boundary in V2. Seven elapsed days alone are insufficient evidence for personalization. Live CGM performance, prospective calibration, and clinical use remain unqualified.

## Point accuracy and interval coverage

Each cell shows the frozen Phase 06 MAE followed by the personalized MAE in mg/dL. Each participant has equal weight. Both methods score the same four outcomes on the same forecast windows, including retrospective windows where the output gate would abstain.

| Warm cohort | People | Windows | 30 min | 60 min | 90 min | 120 min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| T1D-UOM | 9 | 28,355 | 14.83 → 14.83 | 24.21 → 24.21 | 29.60 → 29.16 | 32.90 → 32.27 |
| BrisT1D-Open | 16 | 110,985 | 17.82 → 17.82 | 29.23 → 29.23 | 35.22 → 34.87 | 38.21 → 37.74 |

Manchester's full replay matched the archived report byte for byte. Bristol was previously examined in Phase 06. Its locked Phase 07 transfer comparison used all 20 source files, with 16 people supplying five-minute evaluation windows. For 13 of 16 people, personalization reduced 120-minute MAE. The participant-bootstrap 95% interval for the mean change was −0.79 to −0.22 mg/dL. The gain was present in both the first warm week and later weeks. Source-clock 00–06 and 06–12 comparisons are descriptive. Sleep state, circadian timing, and dawn phenomenon cannot be inferred from these groups. Neither cohort was used here to tune the candidate.

| Participant-averaged coverage of nominal 90% intervals | 30 min | 60 min | 90 min | 120 min |
| --- | ---: | ---: | ---: | ---: |
| Manchester | 88.7% | 88.9% | 89.4% | 89.9% |
| Bristol | 86.3% | 86.2% | 86.7% | 87.6% |

The target was missed in both cohorts. In Bristol, 55 warm windows had at least one nonpositive lower limit and would have been withheld by the existing all-horizons output gate. The studies use source event-time replay. Actual device-to-server delays and prospective pen data are outside this evidence. [Manchester data](https://zenodo.org/records/17361905) · [Bristol data](https://doi.org/10.5523/bris.33z5jc8fa6tob21ptrugzqog08)

## Observation period and data sufficiency

The separate Manchester comparison starts each person's observation at their first archive CGM reading. The original locked-model replay starts its seven-day timer at the first eligible forecast cutoff. For the comparison below, each fixed bias estimate uses outcomes fully observed by its own landmark. All arms are scored on the same 26,069 later windows from nine people once the 14-day boundary and the original warm-up have both passed. The fixed estimates use the existing 24-window minimum, shrinkage and bounds. The 24-window minimum is a candidate setting, without clinical significance.

| Observed days | People with any mature feedback / all CGM participants | Mature four-horizon windows | Median occupied five-minute slots | Fixed correction 120-min MAE |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 8 / 17 | 950 | 92.7% | 32.29 |
| 7 | 8 / 17 | 2,292 | 95.3% | 32.24 |
| 14 | 9 / 17 | 4,593 | 93.3% | 32.20 |

At day seven, 13 people had recorded carbs and 11 had recorded bolus entries. Five-minute slot occupancy is a descriptive density measure affected by device cadence. Some source records have a different cadence. Duplicates within a slot count once. The median longest run of empty slots was 80 minutes at day seven. Confirmed food identity, actual pen injection provenance, physical activity, sleep, stress and reviewed individual physiology are unavailable in this comparison. Missing observations remain unknown.

On the identical later windows the frozen 120-minute MAE was 32.61 and the locked rolling profile achieved 32.03. The paired participant-bootstrap interval for the difference was −1.00 to −0.18 mg/dL. Results are descriptive given nine participants, correlated windows and previous examination of this cohort. Seven days remains a useful check on history and missingness.

## Meal history and user corrections

The matched-meal replay reproduced mixed results. On 1,305 pooled windows the context-enriched meal candidate moved 120-minute MAE from 37.73 to 37.90. On 3,525 Manchester windows it moved MAE from 37.68 to 37.61. Keep it exploratory. A confirmed meal revision can change the historical inputs used in later research. A user's edited meal or chosen injection supplies context only. The forecast target remains subsequently observed glucose. Verified insulin sensitivity, insulin on board, and causal meal, exercise or sleep effects require additional evidence.

## Verification and handoff

The qualification used the Phase 06 prospective branch at `e2b74c808c06dd36abe9b3c12de9a5866a32707c`, the pooled Phase 07 profile SHA-256 `7be5941ba20bb02ff671493b738d44d1ab031e37535fbc32c4dec61b6b46c2c2`, and its verified Phase 06 model digests. The Phase 07 folder has 29 passing tests. All 162 tests across Phases 05–08 passed. Ruff passed and mypy checked all 19 Phase 07 Python files. The real frozen artifacts ran through the public CLI with fictional cold, supported warm, sparse warm and broken-current-history inputs. The broken input produced no forecast.

The separate V2 synthetic lifecycle test passed on checkout `75b62dc`. Its tested lifecycle and test file match the versions at Prasanna's `04936d37`. This checks model identity, distinct evaluator and reviewer roles, synthetic activation, monitoring and rollback. The team can attach the candidate profile digest, baseline model manifest and aggregate evaluation digest to that lifecycle. Reviewed, authorized observation revision identities must come from the canonical V2 backend. The retrospective archive scores do not supply them or authorize activation.

The wider Windows suite returned 294 passed, 2 failed and 66 skipped. Both vision failures also reproduced on the Phase 06 parent checkout. One requires permission to create file symlinks and the other fails during worker pipe cleanup after a timeout. The 66 disposable-service cases require the dedicated database environment. This run covered offline research and the synthetic lifecycle. It did not qualify live services or the patient application.

## Reproduction

From the repository root, use the existing Phase 06 environment. Set the archive, model directories, pooled profile and fresh output paths in the command below. The externally delivered evidence ZIP also includes the Bristol evaluator and pinned Phase 06 reader, a synthetic CLI check, aggregate results, and the research patch.

```powershell
$env:PYTHONPATH = 'phases/phase-07-personalization;phases/phase-08-safety;phases/phase-06-forecasting/src;phases/phase-05-memory/src;apps/api/src'
$inputs = @('--source', $uom, '--history', $historyPooled, '--analogues', $analoguePooled, '--profile', $pooledProfile)
& $python phases/phase-07-personalization/readiness_study.py @inputs --output $newReadinessReport
& $python phases/phase-07-personalization/validate_uom.py @inputs --context-availability event-time-replay --output $newForecastReport
& $python -m pytest -q phases/phase-05-memory/tests phases/phase-06-forecasting/tests phases/phase-07-personalization/tests phases/phase-08-safety/tests
```
