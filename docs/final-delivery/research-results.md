# Consolidated research results

## Retrospective forecast evaluation

Participant-balanced mean absolute error in mg/dL at 30 / 60 / 90 / 120 minutes. Comparisons use matching opportunities within each cohort. Windows overlap and cohort variants must stay separate.

| Cohort, native cadence | People / windows | Frozen forecast | Persistence |
|---|---:|---|---|
| Bristol, 5 min | 16 / 115,887 | 17.84 / 29.27 / 35.34 / 38.41 | 21.22 / 34.16 / 42.42 / 47.83 |
| D1NAMO, 5 min | 9 / 1,282 | 14.00 / 27.71 / 37.68 / 44.64 | 17.37 / 30.15 / 39.47 / 45.99 |
| Shanghai, 15 min | 12 / 7,724 | 12.41 / 23.06 / 31.32 / 37.81 | 14.81 / 25.66 / 34.40 / 41.28 |
| Dutch Abbott, 15 min | 10 / 9,385 | 14.54 / 25.12 / 32.41 / 38.26 | 16.17 / 26.54 / 34.21 / 40.58 |

[Exact four-cohort comparison at 146b677](../../phases/research_qualification/forecast/results/comparison.json). The additional [all-horizon cohort table at f2770bf](../../phases/research_qualification/advanced/forecast/results/cohort-horizon.csv) reports Manchester, Bristol, D1NAMO, Dutch, Shanghai and the original held-out OhioT1DM, AZT1D and PhysioCGM strata with their own denominators.

Bristol 5-minute 120-minute interval coverage rose from roughly 84% to 86% with variability adjustment, while mean width increased from 139.58 to 144.89 mg/dL. The nominal target was 90%. The two-hour point forecast identified 0 of 1,330 represented five-minute Bristol low runs and 0 of 371 warm Manchester runs. These are consecutive measured samples and may be singletons. In the exploratory comparison the targeted candidate increased Bristol two-hour MAE by 3.01 mg/dL and reduced D1NAMO MAE by 2.95. All eight selective gates failed their transfer criteria. An exploratory 15-minute comparator lowered Bristol MAE from 12.30 to 10.83 with 85.5% interval coverage. [Frozen interval comparison](../../phases/research_qualification/forecast/results/comparison.json) · [Advanced metrics and low-run definitions at f2770bf](../../phases/research_qualification/advanced/forecast/README.md)

## Personalization, memory and engineering

| Evidence | Result |
|---|---|
| Retrospective warm-history personalization, 739d3c4 | Manchester 120-minute MAE was 32.90 population, 32.27 locked, 32.42 half and 32.49 monitored half. Bristol was 38.21, 37.74, 37.83 and 37.89. Three Bristol participants worsened with locked adjustment, one with half adjustment, and three with monitored half. [Detailed comparisons](../../phases/research_qualification/advanced/personalization/README.md) |
| Synthetic memory, cba8d22 | 48 held-out queries. Contextual nDCG@3 was 0.585 against 0.469 for structured ranking. Withdrawing context reduced contextual nDCG to 0.391 with identical coverage. Human judgments are pending. [Retrieval evidence](../../phases/research_qualification/advanced/memory/README.md) |
| Synthetic Windows runtime, 4cda582 | In-memory episode rebuild median was 314.56 ms over 105,120 CGM readings and 365 meals. The full canonical query refused the longer workload. [Scaling data](../../phases/research_qualification/advanced/system/results/scaling-windows.json) |
| Software verification, 4287e2a | Clean Windows bundle restore had 404 passes and two environment skips. Hosted research had 251 passes and one skip on each OS. Hosted services had 103 passes and three skips, including tests for interrupted transactions and exact replay after application restart. [Restored-suite summary](../../phases/research_qualification/advanced/README.md) · [Cross-platform research run](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48328738449) · [Real-service workflow](https://github.com/prasanna-dev-codes/t1d-ai-management/actions/runs/48328738692) |

The research contribution is the combination of auditable evidence capture, participant-level and outcome-stratified forecasting evaluation, and controlled tests of retrieval and personalization failure. The [manuscript](../../phases/research_qualification/advanced/paper/MANUSCRIPT.md) links exact profiles and source partitions. The independent prospective workflow has a synthetic rehearsal and statistical analysis plan. Clinical effectiveness remains unevaluated. [Prospective protocol](../../phases/research_qualification/advanced/study/ANALYSIS_PLAN.md)
