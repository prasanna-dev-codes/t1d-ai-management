# Milestone G acceptance matrix

Run against the exact integration SHA using disposable services, an approved synthetic study and pinned fixtures. P0 gates release of the affected scenario, P1 gates the corresponding feature claim. Reuse the listed tests under tests/integration unless indicated. Proposed composition checks remain pending.

| ID and priority | Preconditions and action | Expected result | Existing evidence and gap |
|---|---|---|---|
| N01 P0 | Authorized researcher and scoped study. Use enrollment/fixture setup then open workspace. | Access limited to approved subject and role. | test_events.py and test_milestone_d_browser.py. Confirm final enrollment provisioning and handoff. |
| N02 P0 | Import supported CSV. Preview then commit and inspect chart. | One durable receipt with measured timestamps. | test_milestone_d.py. Actual Abbott format separate. |
| N03 P1 | Approved image artifact. Recognize, correct label, confirm measured portion. | Confirmed food and weight drive nutrition and provenance. | test_vision_candidate.py and test_cycle1_meal.py. Compose candidate-to-correction flow. |
| N04 P0 | Record actual pen delivery, activity and sleep. | Typed histories retain source and effective times. | test_milestone_d_browser.py. Include same records in later evidence. |
| N05 P0 | Seed approved history. Retrieve past meal then capture and replay forecast. | Exact membership, model digest and uncertainty shown. | test_memory.py, test_canonical_forecast.py and tests/test_phase08_release_qualification.py. Bind replay and UI in final scenario. |
| N06 P0 | Pin baseline/candidate, independent receipt and later outcomes. Evaluate, review, generate report. | Valid pair and outcomes link to reviewed lifecycle and report, with safe fixture release rules. | test_personalization_journal.py and test_context_capture.py. Missing integrated observed-outcome binding and complete scenario manifest. |
| I01 P0 | Remove history or supply unsupported cadence. | Explicit unavailable/abstention, no invented values. | tests/test_phase08_release_qualification.py and Phase 06 research tests. Verify final UI states. |
| I02 P0 | Reimport duplicates and conflicting values. | Idempotency for duplicates, explicit conflict with no silent overwrite. | test_milestone_d.py. Reuse. |
| I03 P1 | Unknown or misclassified food, mixed meal, or missing nutrient reference. | Explicit correction, component confirmation and missingness. | test_vision_candidate.py and test_cycle1_meal.py. Exercise mixed/unknown corrections through UI. |
| I04 P0 | Unknown quantity or plan-only pen record, missing/revoked settings, partial activity/sleep. | Unknown stays unknown, plan never becomes actual, revoked settings excluded. | test_milestone_d.py and test_context_capture.py. Add effective setting binding after implementation. |
| S01 P0 | Second patient/study, wrong role, withdrawn consent or source. Retry read/replay/report. | Scoped denial without disclosed evidence or unauthorized transitions. | test_events.py, test_memory.py and test_personalization_journal.py. Exercise after capture in final scenario. |
| S02 P0 | Modify pinned forecast or qualification evidence. Attempt replay and lifecycle change. | Integrity failure and no activation. | test_canonical_forecast.py and test_personalization_journal.py. Extend to new outcome binding. |
| S03 P0 | Expire evidence or fail required audit on release. | No evidence released and no partial state. | test_memory.py and test_canonical_forecast.py. Recheck new report path. |
| O01 P0 | Interrupt disposable DB, restart app, replay request. | Atomic rollback and one durable receipt after retry. | advanced/system/service_recovery.py. Reuse. |
| O02 P1 | Graph unavailable, model missing or worker times out. | Explicit unavailable or approved fallback, worker slot released. | test_memory.py, test_vision.py and tests/test_vision_core.py. Verify user messaging. |
| O03 P0 | Open stale browser form. Concurrently correct same record then submit. | Conflict surfaced, refresh authoritative state, no lost update. | test_events.py and test_milestone_d.py. Add integrated stale browser check. |
| O04 P0 | Use 7/30/90/365-day CGM fixtures. Exercise fresh capture and saved replay. | Current overflow fails closed. Future bounded reads preserve exact membership and replay. | advanced/system/test_system_scaling.py. Add persistent-service regression with bounded implementation. |

The priority gap is N06. A successful fixture replay alone cannot pass it. See [Cycle 2 evidence gates](../cycle2-evidence-acceptance.md).
