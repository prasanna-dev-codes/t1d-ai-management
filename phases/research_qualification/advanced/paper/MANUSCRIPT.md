# Retrospective glucose forecasting and retrieval of prior meal responses in a pen-based T1D research platform

## Research question

Can a system retrieve relevant meal histories and reduce average forecasting error while retaining adequate performance during uncommon glucose outcomes? The distinction matters for this platform. A model may improve on carrying the last sensor value forward and still miss nearly every future low. The endpoints here are offline prediction error, uncertainty, availability and evidence integrity. The study did not measure treatment benefit or insulin dose accuracy.

## System and analysis

The application records confirmed meals, observed glucose, injections and context as scoped revisions. Permissions, consent, source approval, observation time and time of availability determine which evidence a capture can use. A saved snapshot pins its evidence and ranking version. Memory retrieves historical meal responses from eligible patient-specific episodes. The two evaluated rankers use structured meal information or add observed context. Returning a prior episode after its current authorization is withdrawn would invalidate the result. We exercised correction, missingness and withdrawal on fictional records.

The pooled five-minute forecaster was developed on participant-disjoint splits from OhioT1DM, AZT1D and PhysioCGM. It uses recent sensor history, available event context and indicators for missing fields. Validation selected a history regressor for 30 minutes and a blend with historical analogues at longer horizons. A separate ridge model handles native fifteen-minute measurements. Persistence predicts the last observed reading at all horizons. Archived event timestamps permit retrospective ordering. They do not establish what a server received at forecast time. We kept cadences separate and counted only measured targets in the supported segments.

Three analyses address different questions. The original held-out test partitions comprised 22,800 windows. External transfer analyses reused previously inspected cohorts and therefore remain retrospective comparisons. Fictional application and study exercises assess engineering behavior. No prospective participant outcomes enter these results. Errors in mg/dL are averaged within each participant and then across participants. The forecast protocol resamples whole participants for paired uncertainty. Overlapping windows, nested warm-history subsets and overlapping device strata preclude treating the sums across tables as independent observations. The source manifest and frozen five- and fifteen-minute model hashes are in the [forecast model card](../../forecast/MODEL_CARD.md).

## Forecast accuracy, uncertainty and failure during lows

| Previously examined external population | Participants | Matched windows | Model MAE at 30 / 60 / 90 / 120 minutes | Persistence MAE at the same horizons |
| --- | ---: | ---: | --- | --- |
| Bristol, 5-minute | 16 | 115,887 | 17.84 / 29.27 / 35.34 / 38.41 | 21.22 / 34.16 / 42.42 / 47.83 |
| D1NAMO, 5-minute | 9 | 1,282 | 14.00 / 27.71 / 37.68 / 44.64 | 17.37 / 30.15 / 39.47 / 45.99 |
| Shanghai, 15-minute | 12 | 7,724 | 12.41 / 23.06 / 31.32 / 37.81 | 14.81 / 25.66 / 34.40 / 41.28 |
| Dutch Abbott, 15-minute | 10 | 9,385 | 14.54 / 25.12 / 32.41 / 38.26 | 16.17 / 26.54 / 34.21 / 40.58 |

Table 1 reports the frozen external comparison at PR #4 commit `146b677`. The [comparison artifact](../../forecast/results/comparison.json) identifies each dataset/cadence partition. Exact point-profile identities and interval definitions accompany the model card.

In warm Manchester histories, 590 issued 120-minute targets below 70 mg/dL belonged to 371 distinct consecutive measured low runs. The point forecast identified zero. In the five-minute Bristol records it identified zero of 1,330 represented runs. For native fifteen-minute Bristol records it identified 15 of 202. Runs are consecutive measured low samples within the same eligible segment. They can consist of a single measurement. We did not adjudicate clinical episodes. The combination of overlap and persistent errors makes both window and run denominators necessary.

We evaluated one new long-horizon trend candidate under a predeclared protocol. Its 120-minute MAE fell by 2.95 mg/dL on D1NAMO but rose by 3.01 on Bristol. A shorter exploratory prediction using half the recent 15-minute change achieved Bristol MAE 10.83 compared with 12.30 for persistence. Its transferred interval covered 85.5% with mean width 41.44 mg/dL. Its sampling frame still required complete later outcomes. Neither comparison establishes operational performance.

Widening Bristol intervals based on recent variability improved 120-minute coverage from about 84% to 86%, below the nominal 90%. A feature-distribution filter issued on 86.3% of Bristol opportunities. Its 120-minute mean error was 36.21 on issued and 50.21 on withheld windows. It missed the prespecified 90% issuance requirement, and the undetected lows persisted. Coverage, width and availability must be interpreted together. The [reliability report, chart and all-horizon table](../forecast/README.md) identify the protocol at `7ad4087`, model hashes, original and external partitions and suppression policy.

## Personalization, memory and sensitivity to missing context

The locked personal profile adjusts forecasts on previously observed warm histories. We compared it against the population model, halved adjustments, and halved adjustments gated by matured prior feedback. At 120 minutes Manchester MAE was 32.90, 32.27, 32.42 and 32.49 respectively. Bristol MAE was 38.21, 37.74, 37.83 and 37.89. Three of 16 Bristol participants deteriorated with the locked method. Halving the offset reduced that count to one, while the monitored method again had three. The largest observed increase fell from 0.13 to 0.02 mg/dL. These data favor retaining the locked profile for comparative offline research. Mean benefits can coexist with participant-level deterioration. Eight fictional monitoring scenarios explored feedback delay and rollback. They supply no prospective stopping-time estimate. [Warm-history results and protocol, commit 739d3c4](../personalization/README.md)

On 48 held-out fictional queries from eight fictional people, contextual nDCG@3 was 0.585 against 0.469 for structured ranking under the context target. Withdrawing the context source reduced the score to 0.391 while both configurations returned results for 40 queries. Under the nutrition target the original comparison favored structured ranking. The authored target rewards particular similarities and cannot supply an independent human judgment of relevance. Two separate blank reviewer packets are ready. [Perturbation study, commit cba8d22](../memory/README.md)

![Interval width across horizons, 120-minute personalization differences and synthetic retrieval under two relevance targets](component-comparisons.png)

Figure 1 uses the Bristol five-minute interval comparison and 48-query synthetic target at `146b677`, plus the nine-person Manchester and 16-person Bristol warm-history aggregates at `739d3c4`. The [renderer](figure.py) names each input file, result key and unit. The final release manifest pins the figure bytes and exact software tree.

## System performance, reproducibility and limits

The canonical capture path has a per-kind revision bound. For the test fixture, a one-day and a seven-day capture fit the bound, whereas a thirty-day history at five-minute cadence exceeded it. Its safe refusal prevents an incomplete history from silently supporting a result. In-memory construction over 105,120 glucose readings and 365 meal anchors took approximately 315 ms median on one Windows machine. This measures local computation only. Disposable database and graph measurements, repetition counts and the machine-specific limits are recorded alongside the [scaling code](../system/history_scaling.py). The bounded-window design requires an explicit shared decision on exact membership and replay.

![Median warm runtime by algorithm and length of synthetic history](history-scaling.png)

Figure 2 uses the authored Windows 1-, 7-, 30-, 90- and 365-day benchmark, implemented at `4cda582`. The [source measurements](../system/results/scaling-windows.json) include counts, machine information and sampling bounds. The shaded region exceeds the canonical revision limit for five-minute data. No capture latency is plotted there. [Hosted service measurements](../system/results/services-linux.json) cover database and graph operations separately.

Missing meals, injections or activity can represent unrecorded observations. Device selection, archival availability, absence of independent ratings, calibration drift and small samples limit generalization. No model was promoted for live forecasts, alerts or dosing. The next empirical test is a preregistered shadow comparison with an independent receiver, a complete schedule of opportunities, a held-out analysis lock and adjudication of missing and withdrawn outcomes. The [analysis plan](../study/ANALYSIS_PLAN.md) defines the primary estimand, uncertainty procedure and a sample-size illustration. Numerical simulation, clinical validation and deployment require separate evidence.

## Sources

Marling and Bunescu describe OhioT1DM's collection and governed distribution. Access for reproduction must follow the originating institution's process. [The OhioT1DM Dataset for Blood Glucose Level Prediction, 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7881904/)

Dubosson and colleagues describe D1NAMO's multimodal collection. The eligible participant and window counts in this report come from our cadence and target rules. [The open D1NAMO dataset, 2018](https://doi.org/10.1016/j.imu.2018.09.003)

Zhao and colleagues describe the Shanghai diabetes cohort and its measurements. The reported Shanghai comparison uses the T1D subset that passed the native-cadence requirements. [Scientific Data, 2023](https://www.nature.com/articles/s41597-023-01940-7)

The Bristol and Manchester records identify the originating datasets. Archive hashes and eligible participants are pinned by the respective experiment. [University of Bristol data repository](https://data.bris.ac.uk/data/en_GB/dataset/33z5jc8fa6tob21ptrugzqog08) · [Manchester repository record](https://zenodo.org/records/15806142)
