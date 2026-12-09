# Personalization deterioration and shadow monitoring

**Retain the locked Phase 07 profile for offline comparison.** Halving its offset reduced the largest observed individual deterioration, but mean 120-minute error increased on both previously inspected cohorts. The monitored half-offset also failed the prespecified preference rule. These datasets provide no estimate of prospective availability and no authority to change treatment settings.

| Cohort and method | Matched warm windows | Participant-balanced MAE at 90 / 120 minutes (mg/dL) | People improved / worsened at 120 minutes | Worst increase at 120 minutes (mg/dL) | 120-minute interval coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Manchester, population | 28,355 | 29.60 / 32.90 | Reference (9 people) | 0 | 89.42% |
| Manchester, locked | 28,355 | 29.16 / 32.27 | 8 / 1 | 0.22 | 89.85% |
| Manchester, half | 28,355 | 29.26 / 32.42 | 9 / 0 | 0 | 89.95% |
| Manchester, monitored half | 28,355 | 29.34 / 32.49 | 9 / 0 | 0 | 89.74% |
| Bristol, population | 110,985 | 35.22 / 38.21 | Reference (16 people) | 0 | 84.48% |
| Bristol, locked | 110,985 | 34.87 / 37.74 | 13 / 3 | 0.13 | 87.62% |
| Bristol, half | 110,985 | 34.93 / 37.83 | 15 / 1 | 0.02 | 87.57% |
| Bristol, monitored half | 110,985 | 34.98 / 37.89 | 13 / 3 | 0.02 | 86.68% |

Deterioration is positive mean paired absolute-error difference for a participant. The reported maximum is descriptive across this small sample. Short-horizon predictions remained identical at 30 and 60 minutes by design. Each retained window had a complete four-horizon outcome. MAE and coverage use all matched warm opportunities; the result files also count forecasts that would be withheld by the offline positive-domain release rule. The half-offset candidate uses the locked personal interval radius; the monitored candidate independently falls back to the frozen radius at a horizon whenever it uses the population point. Neither alternative qualifies an interval.

The three Bristol participants with worse locked 120-minute MAE had a median of 78 matured two-hour-spaced feedback origins in the preceding week and a median 99.45% of windows with sufficient monitor support. Their median recorded carbohydrate availability was 50.78%, with zero observed sleep and activity coverage in those histories. Across eligible supported windows their median fraction of previous origins favoring the locked profile was 49.05%. A long archive or a high feedback count alone did not guarantee a beneficial correction. The Manchester deterioration group had just one person; subgroup history descriptors are suppressed. Archived labels carry retrospective temporal assumptions. Features available through the CGM proxy or meal record cannot resolve missing insulin exposure, stress or exercise.

**Monitor behavior.** The protocol was frozen at commit `535bcd9`. It selects origins at least 120 minutes apart, waits for all four outcomes, and scores only feedback that has matured by the current cutoff. The reference model continues to run in shadow when the monitor returns to population. Eight synthetic scenarios include a benefit that reverses, sparse and absent feedback, a long gap, and sustained underperformance. Fallback arrived eight hours after the first abruptly worse origin, and 24 hours after the first gradually worse origin in the authored series. These delays depend on the fixture's chosen losses. An excluded or unrecorded outcome cannot authorize a switch. The transition fixture validates against the existing journal request schema. A human reviewer, current scope, an active candidate and the existing journal’s checks are still required for any application transition. The script never submits a transition. [Scenario outputs](results/monitor-scenarios.json)

**Reproduction.** Use Python 3.12 and PR #4's research dependencies. Add the checkout's Phase 06 `src`, Phase 07 directory and Phase 05 `src` to `PYTHONPATH`. From this directory run the following commands with new local output paths. The published PR #4 handoff includes the independently pinned Bristol loader under `replay-readers/support`. Prior results and archive checksums are in [Manchester](results/manchester.json), [Bristol](results/bristol.json) and the [frozen protocol](protocol.md).

```sh
python personalization_monitor.py --cohort manchester --source "$UOM_ZIP" --profile "$MODEL_ROOT/phase07-release/pooled-inference.json" --history "$MODEL_ROOT/history-v4/pooled" --analogues "$MODEL_ROOT/analogues-v5/pooled" --output "$OUT/manchester.json"
python personalization_monitor.py --cohort bristol --source "$BRISTOL_DIR" --bristol-reader "$HANDOFF/replay-readers/support/validate_brist1d.py" --profile "$MODEL_ROOT/phase07-release/pooled-inference.json" --history "$MODEL_ROOT/history-v4/pooled" --analogues "$MODEL_ROOT/analogues-v5/pooled" --output "$OUT/bristol.json"
python monitor_scenarios.py "$OUT/scenarios.json"
```
