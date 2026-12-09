# Feature availability in this evaluation

This matrix records what the **versioned study adapters actually consume**. “Unknown” means the study cannot support that interpretation. A recorded source field alone does not establish completeness or accuracy.

| Source | CGM and meal context | Insulin | Activity, sleep and routine |
| --- | --- | --- | --- |
| OhioT1DM | CGM, timestamped recorded carbohydrate. Confirmed food identity, measured portion and full nutrient vector unavailable to these model inputs. | Recorded bolus and basal records, no reviewed pen-product linkage. | Extended adapter accepts recorded exercise, sleep, work and sensor sleep on applicable records, separately with missingness. Source clock is descriptive. |
| AZT1D | CGM, carbohydrate values with ambiguous zero flags. Mixed glucose/blood-glucose fields retain uncertainty. | Explicit total bolus delivered from the original device. Source basal units unverified. This does not establish pen exposure. | Device mode supplies context, without sleep, exercise or stress inference. |
| PhysioCGM | This adapter uses EGV measurements only. | Unknown. | Unknown. |
| T1D-UOM | CGM, reported carbohydrates where available, missing/conflicting entries screened. | Source bolus entries available, no confirmed product-specific pen history. | No verified sleep, activity, local timezone or routine supplied to the adaptation experiment. |
| BrisT1D-Open | CGM and positive recorded carbs in the processed files. | Aggregated pump insulin excluded from this transfer comparison. | No activity, sleep or routine features in the locked transfer adapter. |

None of these comparisons verifies patient-level body weight, BMI, stress, illness, ICR, ISF, insulin action curves or full clinical settings. No numerical active-insulin feature is constructed. Confirmed nutrition/food and correction revisions can be exercised through the synthetic canonical-meal bridge. Context ablation is limited to the matched-meal and recorded-context comparisons, plus the sign-stability experiment. The matched-meal candidate uses recorded carbohydrate, CGM context and eligible context where present. Larger meal feature sets lack sufficient verified reference inputs. Clock-time comparisons remain descriptive.

Regression coverage for availability, corrected meal evidence and missing contextual observations resides in the reconciled Phase 06 history-feature and Phase 07 canonical-memory tests. Study adapters preserve source event time without inferring absolute timezone. Sleep, dawn physiology, insulin resistance and causality require independently collected references.

