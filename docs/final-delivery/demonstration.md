# Academic demonstration runbook

Use a disposable approved synthetic study and scoped test authenticator. Enable T1D_ENABLE_MILESTONE_D on the API and T1D_ENABLE_MILESTONE_D_UI on Next.js, then open /research/milestone-d. Use the committed synthetic-libre-history.csv fixture in tests/fixtures/milestone-d. Run using the local test setup in the linked qualification report. Pre-stage local evidence from the verified recovery package and use these reports when a service is unavailable. Present the synthetic app and offline experiments as separate demonstrations.

## Five minutes

| Time | Presenter action and expected result |
|---|---|
| 0:00–0:45 | Introduce the challenge of linking meals and glucose over time. Sketch the app → canonical data → metabolic research → evidence and audit architecture. |
| 0:45–1:45 | In the authorized workspace preview and commit synthetic CGM, then show its measurement-time chart and gaps. |
| 1:45–2:45 | Select and confirm a food and measured portion. Show nutrient totals and the linked pen, activity and sleep records. |
| 2:45–4:15 | Show one synthetic past-meal retrieval and one stored synthetic forecast with intervals and provenance. Use the prepared reports if those services are unavailable. |
| 4:15–5:00 | Show one abstention and the two-hour low-glucose finding. Explain independent relevance review and the next governed study. |

## Fifteen minutes

| Time and topic | Setup and action | Expected result and contribution | Limit and fallback |
|---|---|---|---|
| 0–2, introduction, problem and architecture | Open the diagram or draw UI, scoped API, PostgreSQL and research modules. Explain missing context and measurement time. | Audience sees how records become versioned evidence. | Use the integration guide if the app is unavailable. |
| 2–3, workspace | Sign in with the synthetic scoped test account and select the study. | Authorized history and data entry, with scope and consent enforced. | Show Cycle 2 acceptance evidence offline. |
| 3–4, CGM import | Preview and commit the sample CSV. | Counts, receipt and chronological chart. | The fixture is synthetic. Show the import fixture and qualification report if capture fails. |
| 4–5, food recognition and confirmation | Use the separately authorized model/photo if qualified. Otherwise open manual food selection and confirm. | Human confirmation binds the catalogue reference. | Food-model activation is gated. Show the verified engineering evidence and demo manual entry. |
| 5–6, portion and nutrition | Enter a measured portion and confirm the meal. | Deterministic totals with explicit missingness. | Image-assisted estimates require separately qualified evidence. Use the measured-meal workflow and report. |
| 6–7, delivery, activity and sleep | Open pen history, log an actual synthetic injection, then add activity and sleep. | Plans and actual delivery stay distinct. Context has timestamps. | Use prepared synthetic records if forms are unavailable. No pump or dose calculation. |
| 7–9, memory | In a pre-seeded approved fixture, retrieve a similar past meal. | Eligible revisions and past response evidence. | Synthetic relevance demonstration. Use the robustness report if the graph is down. |
| 9–11, forecast and uncertainty | Capture and replay the synthetic forecast. Show the four horizons and intervals. | Evidence pins observed inputs and the model version. | Show the archived synthetic replay and contrast with the retrospective interval plot if capture is unavailable. |
| 11–12, personalization | Show the locked versus monitored profile comparison. | Average gains coexist with participant deterioration. | Offline research. Use the published comparison and synthetic rollback scenario. |
| 12–13, safety and provenance | Show a missing-history abstention or withdrawal denial plus the persisted capture/export audit lineage. | Release depends on current permissions and eligible pinned evidence. | Use the synthetic test evidence. Numerical treatment stays gated. |
| 13–15, report, limits and validation | Open the protocol report or the sealed study rehearsal extract. Present the low-run failure, outstanding reviewer judgments and proposed independent receipt-to-outcome evaluation. | Academic contribution and defined validation plan. | End-to-end observed outcome integration awaits Cycle 2 acceptance. Use archived aggregate reports. |

[Workspace and synthetic app](../unified-milestone-d-qualification.md) · [Cycle 2 evidence](../cycle2-evidence-acceptance.md) · [Forecast and memory evidence](../../phases/research_qualification/advanced/README.md) · [Study rehearsal](../../phases/research_qualification/advanced/study/rehearsal-5.json)
