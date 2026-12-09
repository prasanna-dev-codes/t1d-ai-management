# Offline forecast release and extreme-outcome assessment

**Decision.** Keep the finite-output and positive-domain interval gate for offline evaluation. Withhold all four horizons when the output is invalid. The gate establishes structural validity of a computed forecast. The data show substantial residual risk in structurally valid forecasts and do not support point-based alerts.

The assessed profile, data sources and model digests are pinned in the [personalization card](../personalization/MODEL_CARD.md) and [aggregate replay](../personalization/results/stability-final.json). The 70 and 180 mg/dL cutpoints below label measured outcomes retrospectively. Each cell counts correlated forecast windows. No counts represent distinct clinical episodes. The full report includes population, locked and alternative point forecasts and min/median/max participant sensitivities. [Published CGM outcome bands](https://pmc.ncbi.nlm.nih.gov/articles/PMC6973648/)

| Minutes | Issued low TP / FN / FP | Mean low bias | Low interval coverage | Issued high TP / FN / FP | Mean high bias | High interval coverage |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 57 / 487 / 24 | +23.4 | 73.9% | 3,955 / 1,058 / 755 | −10.7 | 81.1% |
| 60 | 6 / 555 / 3 | +46.3 | 66.0% | 2,983 / 1,982 / 1,029 | −29.1 | 73.6% |
| 90 | 1 / 571 / 0 | +55.0 | 66.4% | 2,147 / 2,785 / 917 | −46.2 | 67.4% |
| 120 | 0 / 590 / 2 | +62.8 | 64.4% | 1,577 / 3,342 / 725 | −58.1 | 63.9% |

Bias is prediction minus observed glucose in mg/dL on issued windows in each outcome stratum. Coverage is empirical within each stratum. Overall participant-averaged coverage for nominal 90% intervals was 88.7–89.9% in Manchester and 86.2–87.6% in Bristol. Manchester issued 28,350 and withheld five warm forecasts, including two observed low at 30 minutes and one observed high at 120 minutes. Bristol withheld 55 warm forecasts. At 120 minutes all nine Manchester participants had zero observed-low sensitivity. Errors and coverage worsen toward both extremes. Aggregate MAE conceals this regression toward central glucose levels.

The sign-stability candidate identified exactly the same low windows; it also reduced 120-minute high true positives to 1,542. As a separate sensitivity analysis, carrying forward the last observation increased 120-minute high true positives to 2,275 while false positives rose from 725 to 2,781, and overall participant-mean MAE rose from 32.27 to 40.14. Borrowed population interval widths triggered 528 withholds for persistence, 72 associated with a later 120-minute low. Thus its issued denominator differs. Its borrowed widths carry no independent calibration. Neither alternative warrants selection as an alert.

| Risk | Classification and release restriction |
| --- | --- |
| Tampered artifact, nonfinite computation, shape or bound violation | Deterministic validation or abstention. Pin digests, preprocessing, dimensions and horizon order; release no fabricated or clipped points. |
| Unqualified cadence, missing or stale input, conflicting clocks | Abstention. Native-cadence experiments require their own qualified artifact and endpoints. |
| Historical retrieval relevance and coverage | Research validation required. A retrieved episode's similarity score cannot establish physiological relevance. |
| Out-of-distribution people or context | Research validation required. Do not infer pen-product behaviour from pump records. |
| Leakage and receipt delay | Deterministic cutoff checks on known timestamps, plus research validation required. Event-time replay does not measure prospective latency. |
| Missing outcomes | Research validation required. Complete archive windows do not measure future collection rates or selection bias. Track all attempted cutoffs and unresolved outcomes prospectively. |
| Undercoverage and false reassurance | Clinical review required. Withhold alerting, medication and individual management decisions. |
| Early personalization | Research validation required. Preserve cold and sparse fallback. Seven elapsed days do not qualify an individual. |
| Active insulin, correction and combined simulation | Unsupported clinical capability. Keep disabled pending separately approved methods and independent references. |

[Review protocols](review-protocols.md), [market-specific product worksheet](india-product-evidence.json) and [Abbott historical format matrix](device-evidence.md) detail the outstanding evidence.

