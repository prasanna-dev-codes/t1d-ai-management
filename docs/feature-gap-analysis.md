# Feature gap analysis

Use the [phase audit](repository-reconciliation.md) for baseline evidence. Prioritize work that changes what later experiments can validly measure.

- **Foundational data gaps.** Phase 02 supports canonical synthetic CGM, delivery, activity and meals. Abbott exports, reviewed product identity, pen-specific logging, profile approval, sleep/stress/routine capture and onboarding are unsatisfied end-to-end. Forecast adapters and categorical insulin context on Archit's branch are reusable research references. They lack live source mapping and reviewed profiles. Resolve V2 revisions and missingness before designing UI or enabling features.
- **Vision to meal confirmation.** The vision tester and training tooling exist. A model handoff, completed portion/reference evaluation and real component confirmation workflow are still absent. Require independent nutrition/portion evidence and exact revisions before integrating meal memory.
- **Memory and forecasting.** Branch packages provide app routes and synthetic artifacts plus retrospective tools. Real relevance, broader independent cohorts, supported native cadence and calibration remain gaps. Recorded carb proxies and retrospective context alone cannot qualify the full factor matrix.
- **Personalization.** The branch compares fixed/rolling correction, context and personal intervals. Meal memory yields mixed results; a follow-up candidate router worsened 120-minute MAE slightly in both evaluated cohorts. Keep eligibility and cold fallback visible; direct meal learning remains gated by confirmed, sufficiently observed responses.
- **Review and safety.** Branch synthetic safety checks give a starting regression suite. Shared real-store and UI review, clinician approval, simulation isolation, and separate governance for protected inputs remain open. Glucose forecasts alone supply no validated insulin-action estimate.
- **Integration seams.** Current health/vision and branch memory/forecast share app wiring, DB session, package/lock and contract generation. Branch tests and migrations need canonical meal revision compatibility and real-store qualification. A branch README diff overlaps the locally modified README at path level. Inspect the actual concurrent hunks in a later approved integration context.
- **Documentation drift.** Keep Phase 03 dates and test scopes distinct; reconcile the stale authorization and branch-dependent docs only after review. The V2 plan supersession and ADR decisions are explicit approval items. [Integration plan](integration-plan.md)

## Abbott historical-export compatibility matrix

All candidates are feasibility work. Validate an authorized export against synthetic golden fixtures before any canonical import.

| Exact model | Market/region | Format and cadence | Availability and provenance | Permission and restrictions | Missingness and outage |
| --- | --- | --- | --- | --- | --- |
| FreeStyle Libre 3 using the cited LibreView workflow; verify exact sensor/app versions | US support evidence; other regions unassessed | Historical download documented; file schema, record categories and sampling unverified | Verify source/app/export version, source clock, delays and export time; no live feed evidence | Authorized historical export and approved study handling required; no assumed API permission | Preserve gaps and duplicate/scan records for adjudication; preview quarantines ambiguity; canonical writes are atomic |
| Other Libre models and regional variants | Record exact model, app and region per candidate | Unknown until sample/schema and cadence are verified | Verify historical availability and provenance independently | Review terms, export restrictions and user/study consent per variant | Unsupported variants unavailable; no inferred values or automatic fallback |
| Automatic synchronization, model/region TBD | Pending vendor/access qualification | Supported method and cadence unverified | Verify end-to-end availability and outage behavior | Obtain supported authorization before implementation | Explicit stale, partial and disconnected states required |

[Abbott workflow documentation](https://www.freestyle.abbott/en-us/support/faq/apps/downloading-glucose-data-from-the-freestyle-libre-3-app.html)
