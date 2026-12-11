# Frozen forecasts for retrospective comparison

Retain the pooled five-minute baseline for offline research. It predicts glucose in mg/dL at 30, 60, 90 and 120 minutes from observed history. The separate native fifteen-minute ridge is an offline comparator. Neither model qualifies for an alert, dose calculation, patient-facing prediction or automatic adaptation.

The five-minute model was developed on OhioT1DM, PhysioCGM and AZT1D. Fit, validation, calibration and test counts, per-dataset counts, feature versions and artifact hashes are in [the inventory](results/artifacts.json). Validation selected the history model at 30 minutes and a history/analogue blend at 60–120 minutes. Models use boosted regression and prior observed trajectories. The 97-column feature vector includes the 12 most recent five-minute observations, observed history, available context and missingness. Archive replay can establish measurement order while the original time of recording may remain unknown. Unavailable meal, pen, stress or sleep information limits interpretation. Actual local clock offsets cannot be derived from a regular cadence. Inputs with gaps cannot be substituted for uninterrupted measurements.

The manifest SHA-256 is `bb5bfdbdb848dc51a9218e6a10af416d40476479226e292ded94d4b61f4b4fde`. The exact component digests and a deterministic fictional inference example are in [the inference probe](results/inference.json). The fifteen-minute ridge uses its own native sequence and frozen Manchester fit, identified by SHA-256 `c01ec24a06a0fc761abd05a3d9a3a62998d10fbfacede5ef1ab5d5fae88ae894`. Study that comparator on separately observed native data. Resampling a fifteen-minute trace onto a five-minute grid cannot qualify the five-minute model.

| Previously studied cohort | Cadence | People / windows | Frozen MAE, 30 / 60 / 90 / 120 min | Persistence MAE, same horizons |
| --- | --- | ---: | --- | --- |
| Bristol | 5 min | 16 / 115,887 | 17.84 / 29.27 / 35.34 / 38.41 | 21.22 / 34.16 / 42.42 / 47.83 |
| D1NAMO | 5 min | 9 / 1,282 | 14.00 / 27.71 / 37.68 / 44.64 | 17.37 / 30.15 / 39.47 / 45.99 |
| Shanghai | 15 min | 12 / 7,724 | 12.41 / 23.06 / 31.32 / 37.81 | 14.81 / 25.66 / 34.40 / 41.28 |
| Dutch Abbott | 15 min | 10 / 9,385 | 14.54 / 25.12 / 32.41 / 38.26 | 16.17 / 26.54 / 34.21 / 40.58 |

Each person has equal weight. Windows overlap. In the fixed 50:50 persistence blend, D1NAMO improved at 60–120 minutes, while Bristol, Shanghai and Dutch participants had worse mean error at every horizon. The predeclared promotion rule failed. On Bristol, conditioning the interval radius on recent variability raised coverage from 82.6–84.3% to 85.3–85.9%. All four horizons missed the 90% target. The aggregate JSON includes widths, interval scores, participant coverage spread, withheld-window counts and bootstrap intervals. Extreme-outcome performance is substantially weaker than average MAE suggests. [Comparison data](results/comparison.json) · [Extreme-outcome assessment](../safety/MODEL_CARD.md)

![Participant-balanced error and interval coverage](results/forecast-comparison.png)

Run Python 3.12 with the application lock plus NumPy 2.5.4, scikit-learn 1.9.1, SciPy 1.18.1 and XGBoost 3.4.1. On the measured Windows run the median feature preparation was 32 ms and load plus prediction was 807 ms. The code reloads weights for each invocation. Python-traced peak allocation was about 57 MiB and excludes native allocations. Warm persistent service latency remains unmeasured. [Runtime probe](results/inference.json)

Institutional study permissions, artifact rights, independent prospective evidence, coverage by device and release governance remain outstanding. Restricted weights and source observations stay with their existing custodians. The application continues to use its separately pinned synthetic fixture.
