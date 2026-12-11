# V2 requirements traceability

Reviewed application: 4a9a73a46b2a2828d4dc791494f5144754026094. Fetch showed no newer Cycle 2 commit, so this audit reuses the [acceptance checkpoint](../cycle2-evidence-acceptance.md) and [engineering closure](../cycle2-engineering-closure.md). Phase references follow [V2 roadmap](../roadmap-v2.md) and [architecture](../architecture-v2.md). Test files below are under tests/integration unless otherwise specified. Qualification is for the synthetic academic scope. P = Prasanna, A = Archit.

| Requirement | Implementation and test evidence | Status | Remaining limit | Owner | Blocks academic delivery |
|---|---|---|---|---|---|
| 02 Canonical data | data/service.py, test_events.py | Implemented and qualified | Long histories hit capture bound | P | Conditional |
| 02 CGM ingestion | milestone_d, test_milestone_d.py | Implemented but not fully qualified | Actual Abbott export compatibility | P | No for fixture |
| 03 Recognition | vision runtime, test_vision_candidate.py | Implemented but not fully qualified | Authorized model and independent benchmark | P | Conditional for image claim |
| 03–04 Food confirmation | Milestone D meal workflow, test_cycle1_meal.py | Implemented and qualified | Recognition-to-confirmation needs target rehearsal | P | No for manual workflow |
| 04 Image portion estimation | Fixture estimator, test_milestone_d.py | Partially implemented | Independent measured-portion benchmark | P | Conditional for estimation claim |
| 04 Measured portion | Milestone D confirmation, test_milestone_d_browser.py | Implemented and qualified | Synthetic catalogue scope | P | No |
| 04 Nutrition | nutrition domain, test_cycle1_meal.py | Implemented and qualified | Real reference review and FPU remain open | P | No for fixture |
| 02 Insulin products and delivery | Milestone D revisions, test_milestone_d.py | Implemented but not fully qualified | Reviewed product metadata and no device connector | P | No for fixture |
| 02 Activity and sleep | Milestone D context, test_milestone_d_browser.py | Implemented and qualified | Synthetic reports | P | No |
| 02 Clinical settings | Versioned review records, test_milestone_d.py | Partially implemented | Effective setting resolution and evidence binding | P | Conditional |
| 05 Memory | memory_service.py, test_memory.py | Implemented but not fully qualified | Human relevance and bounded histories | A/P | No for fixture |
| 06 Forecast | synthetic_forecast, test_canonical_forecast.py | Implemented but not fully qualified | Real release and two-hour low detection unqualified | A/P | No for fixture |
| 06 Uncertainty | Synthetic interval output, forecast comparison | Implemented but not fully qualified | External coverage below nominal | A | No |
| 07 Personalization | Journal and offline profiles, test_personalization_journal.py | Partially implemented | Observed outcomes and independent review missing from integrated lineage | A/P | Conditional |
| 08 Research safety | Context capture and abstention, test_context_capture.py | Implemented but not fully qualified | Settings and source/temporal binding | A/P | Conditional |
| 08 Research reporting | Protocol evidence, test_context_capture.py | Partially implemented | Full scenario evidence manifest | P | Conditional |
| 02/10 Authorization and consent | Scoped RLS and release, test_events.py/test_memory.py | Implemented and qualified | Production identity outside synthetic qualification | P | No |
| 02/10 Evidence provenance | Pinned forecast export, test_canonical_forecast.py | Partially implemented | Independently custodied receipt and outcomes | A/P | Conditional |
| 09 Frontend | Synthetic Milestone D and release views, browser suites | Implemented but not fully qualified | Full workflow on final target | P | Conditional |
| 10/11 System qualification | Hosted Linux DB/graph and offline Windows/Linux CI | Implemented but not fully qualified | Final integration, local Windows and external approvals | A/P | Yes for final acceptance |

[Prior final-delivery risk register](../final-delivery/risks.md) · [Qualified research evidence](../../phases/research_qualification/advanced/README.md)
