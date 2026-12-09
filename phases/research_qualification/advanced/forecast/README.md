# Forecast reliability in retrospective CGM records

**Finding.** The original 590 low outcomes at 120 minutes on warm Manchester windows represented **371 distinct measured low runs across nine participants**. The locked point forecast crossed below 70 mg/dL on none of them. Past rapid decline explains only part of this association. In 440 of the 590 windows the preceding 15-minute change was between −15 and +15 mg/dL. The new long-horizon point candidate and all eight support filters failed their prespecified transfer criteria. Keep the frozen model as the offline reference. These experiments supply no evidence for activating an alert.

## Methods

The [protocol](PROTOCOL.md) was committed at `7ad4087` before the comparisons. OhioT1DM, AZT1D and PhysioCGM use the original pooled model’s participant-disjoint test partitions (22,800 windows), with counts checked against its complete archived fit, validation, calibration and test manifest. Manchester, Bristol, D1NAMO, Dutch, Shanghai and the single-participant T1GDUJA release had all been examined previously. The warm Manchester cohort nests within its population analysis. The Bristol cadences can include observations from the same participant. No pooled cross-cohort effect or genuinely new external validation is claimed.

The archived five-minute history/analogue profile uses manifest SHA-256 `bb5bfdbdb848dc51a9218e6a10af416d40476479226e292ded94d4b61f4b4fde`. Native fifteen-minute results use an independent ridge artifact `c01ec24a06a0fc761abd05a3d9a3a62998d10fbfacede5ef1ab5d5fae88ae894`. Manchester warm rows use the locked Phase 07 profile and recent participant-local interval radii. Source readers distinguish exact native cadences and exclude unsupported intervals, conflicts and late inputs when recording times are observed. All comparisons use the same complete eligible rows within each cohort. Event-time replay cannot establish actual issue or receipt times.

An observed low run is a maximal sequence of consecutive measured samples below 70 within a participant, source partition and accepted cadence segment. One measured sample can constitute a run. For each horizon we count the runs represented by eligible target measurements, the runs with issued forecasts, and the runs with at least one correctly low point. These counts do not describe clinical episodes or runs outside the evaluated targets. Other outcome bands are 70–180 inclusive and above 180. MAE, mean signed bias, interval coverage and width give each participant equal weight within the stratum. Median bias pools windows. Low-window counts are raw. Variation is the 10th/50th/90th percentile of participant MAE; paired MAE differences use 2,000 bootstrap resamples of whole participants, seed 42617. Small cohorts limit interval precision.

## Results

| Cohort and frozen profile | People | Eligible windows | Issued low windows detected at 120 min | Issued low runs detected at 120 min |
| --- | ---: | ---: | ---: | ---: |
| Manchester 5 min, warm personal | 9 | 28,355 | 0 / 590 | 0 / 371 |
| Manchester 5 min, population | 9 | 30,686 | 0 / 620 | 0 / 392 |
| Bristol 5 min | 16 | 115,887 | 0 / 1,789 | 0 / 1,330 |
| D1NAMO 5 min | 9 | 1,282 | 0 / 91 | 0 / 28 |
| Dutch Medtronic 5 min | 8 | 20,750 | 0 / 734 | 0 / 460 |
| Ohio, original test | 3 | 6,550 | 0 / 260 | 0 / 130 |
| AZT, original test | 3 | 4,572 | 0 / 38 | 0 / 35 |
| PhysioCGM, original test | 3 | 11,678 | 0 / 470 | 0 / 353 |
| Bristol native 15 min | 5 | 9,016 | 21 / 407 | 15 / 202 |
| Dutch Abbott native 15 min | 10 | 9,385 | 28 / 242 | 15 / 122 |
| Shanghai native 15 min | 12 | 7,724 | 46 / 499 | 29 / 156 |

The personalized Manchester 120-minute low-outcome mean bias was **+67.9 mg/dL** with equal participant weights; the pooled median bias was **+58.6**. The original release card’s pooled mean used a different weighting scheme. Only 105 of the 590 windows were already falling by at least 15 mg/dL over the preceding 15 minutes. Another 45 were rising by at least 15; 439 lacked recent recorded carbohydrate, bolus or activity context. Of 590, 526 had at least three hours of uninterrupted preceding measurements, so sparse history alone cannot explain the failure. For 99.3% on the participant-balanced measure, the predicted point was closer to the development median anchor glucose than the measured low. At 120 minutes, 1,049 of 42,099 original training labels (2.49%) were low, while 31,814 were in the middle band. Imbalance and central forecasts are observed associations. These records cannot isolate a causal architectural or physiological explanation.

At 120 minutes, the nominal 90% intervals on warm Manchester windows covered 58.6% of low, 96.9% of middle and 60.9% of high outcomes. Mean widths were 139.7, 140.1 and 140.8 mg/dL, respectively. Bristol five-minute coverage fell to 37.5% for lows despite a mean width of 139.6. The full strata include initial glucose range, trend, density and recorded context. Missing context represents unknown exposure.

**Point reliability.** One damped-trend blend addressed the frozen model’s central tendency. Its 120-minute MAE increased by 3.01 mg/dL in Bristol five-minute data and 1.76 on warm Manchester. It decreased by 2.95 on D1NAMO. The native fifteen-minute comparisons did not rescue longer-horizon transfer. No new weights were trained, no architecture sweep was performed, and no nonlinear interval enlargement was used.

**Abstention.** Using only current and historical inputs, a median/IQR distance measured departure from Manchester’s development feature distribution. A second rule measured maximum disagreement with persistence. Compare each cutoff to the existing all-horizons positive-domain rule. The Bristol 90th-percentile distance filter issued 86.3% of eligible windows. Its 120-minute MAE among issued windows was 36.21 mg/dL versus 50.21 among withheld windows. Participant issuance ranged from 68.7% to 94.9%. It missed the 90% minimum issuance criterion, and withholding could not recover the undetected low windows. All gates preserve counts and difficulty of withheld windows at each horizon. These are input-support diagnostics and cannot identify every unseen condition.

**Short horizon.** As an additional offline experiment, a separately defined 15-minute profile extrapolates half the preceding 15-minute change. On Bristol five-minute data it reduced MAE from persistence’s 12.30 to 10.83 mg/dL. The radius calibrated on Manchester gave 85.5% coverage with width 41.44 mg/dL. Two-hour app horizons, alert behavior and clinical eligibility are unchanged. Each short target uses a measured sample within five seconds of its nominal endpoint in the same continuous segment. Eligibility here requires complete four-horizon labels because the comparison starts from the frozen common windows. This can overstate real issuance. Measured delivery, target availability and selective missing outcomes require an independently custodied prospective schedule. The receipt fixtures in the PR #4 handoff explicitly compute lead from receipt rather than inferring it from the sensor clock.

![Low-run detection across forecast horizons and selective forecasting tradeoff](results/forecast-reliability.png)

[Aggregate cohort and horizon table](results/cohort-horizon.csv) · [Complete compressed aggregate results](results/aggregate.json.gz). In the CSV, overall MAE and coverage use all eligible windows. Counts marked issued apply the respective method’s all-horizons positive-domain gate using frozen reference widths. Alternative point models share those reference widths for comparison only. Small one- or two-person accuracy strata and the individual T1GDUJA transfer results are withheld from the distributed metrics.

## Reproduction

Use Python 3.12 with the PR #4 pinned research dependencies. Set `PYTHONPATH` to the checkout’s Phase 05 and 06 source directories, `phases/phase-07-personalization` and `apps/api/src`. Use the checksummed `replay-readers` directory from the verified PR #4 handoff for the `--followup` argument. In the commands below the archive, weight and cache variables refer to local paths held by the authorized custodian. The cache contains participant-level records and stays outside the repository. Use an empty cache directory. The scripts take no network or device actions.

```sh
python build_inputs.py --followup "$READERS" --history "$HISTORY" --analogues "$ANALOGUES" --native "$NATIVE" --profile "$PROFILE" --bristol "$BRISTOL" --uom "$UOM" --d1 "$D1" --dutch "$DUTCH" --shanghai "$SHANGHAI" --t1gduja "$T1GDUJA" --output "$CACHE"
python development_inputs.py --ohio "$OHIO" --azt "$AZT" --physiocgm "$PHYSIO" --history "$HISTORY" --analogues "$ANALOGUES" --output "$CACHE"
python reliability.py --cache "$CACHE" --output "$SCRATCH/aggregate.json"
python publish_results.py --source "$SCRATCH/aggregate.json" --prevalence "$CACHE/fit-prevalence.json" --output "$DELIVERY"
```

The chart uses Matplotlib 3.11.2. Run `python -m pytest -q phases/research_qualification/advanced/forecast` from the checkout root. File and archive rights remain with their custodians. No source observations, individual predictions or weights are included.
