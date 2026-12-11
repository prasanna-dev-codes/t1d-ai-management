# Academic application demonstration

## Install and start on macOS

Use the isolated integration checkout, Docker Desktop with Linux containers,
Python 3.12, uv 0.13.6 and Node 24. From the repository root:

```sh
uv sync --frozen --all-packages
npm ci
T1D_DEMO_RESEARCH=1 uv run --frozen --no-sync python scripts/academic_demo.py
```

The launcher uses the existing disposable Docker runners, verifies the
local PostgreSQL container, creates a new RAM-backed database, applies the
Alembic chain and seeds one authored synthetic study through the normal
application APIs. It starts the API on `127.0.0.1:8001` and the web
application on `127.0.0.1:3000`. Use `T1D_DEMO_API_PORT` and
`T1D_DEMO_WEB_PORT` if those ports are occupied. Press Ctrl+C in the
launch terminal to stop the demo and discard the disposable resources.
The launch terminal supplies the study, patient and four separate synthetic
credentials. Enter only the submitter credential for the main workspace.
Use the corresponding credential only for an independent custody, evaluation
or review action. Keep them local. A fresh launch provisions fresh credentials.

Without `T1D_DEMO_RESEARCH=1` the catalogue, measured meals, CGM, delivery,
context and profile review work with experimental panels off. With it set,
memory, fixture portions, synthetic forecasts, the journal and reports are
available in the disposable session. The default launch is artifact-free.
For approved local ONNX use:

```sh
T1D_DEMO_RESEARCH=1 \
T1D_DEMO_ONNX_ROOT=/absolute/path/to/authorized-candidate \
T1D_DEMO_ONNX_MANIFEST_SHA256="$APPROVED_CANDIDATE_SHA256" \
uv run --frozen --no-sync python scripts/academic_demo.py
```

The candidate uses the existing pinned programmatic runtime. Verify the
supplied manifest digest against the authorization record first. A failed pin
or artifact readiness check stops ONNX-enabled startup. Remove both variables
to launch manually.

## Faculty walkthrough

1. Open `http://127.0.0.1:3000/research/milestone-d`. Enter the local study,
   patient and submitter credential. Inspect the historical dashboard and
   the study authorization status.
2. Open **Forecast research** promptly while the 12 seeded five-minute
   readings are fresh. Select **Capture synthetic forecast**, then
   **Export synthetic forecast evidence** to add the exact observed inputs.
   The chart shows four predictions and their interval markers. Expand
   **Forecast methods and provenance** and **Exact input revisions**. After
   the freshness window elapses, try a new capture to see an abstention.
3. Open **Daily summary**, select today's UTC date and load it. Compare
   observed coverage, confirmed meal nutrition, reported delivery and context.
   Try a date without records to see the unavailable states. Open
   **Canonical timeline** and select **Recent six hours**. Use the category
   filters and select a marker or expand **Inspect observations** to see
   the recorded value and exact revision.
4. Under **Glucose & import**, choose the existing
   `tests/fixtures/milestone-d/synthetic-libre-history.csv`. Use device
   `fictional-device`, **Synthetic Libre fixture** and timezone `UTC`.
   Review accepted, duplicate, conflict and quarantine counts before
   committing selected records. Select 2020-01-01 as a historical date range
   to inspect the imported rows, then clear the range.
5. Find **Synthetic grain bowl** under Food & meals, select its approved
   reference, enter weighed grams and explicit source, review the available
   and missing nutrients, then confirm. Load a historical measured meal into
   the correction form to show immutable revision handling. Use the optional
   image flow only with approved food-only photos.
6. Review the synthetic pen, record a self-report and a separate plan,
   then cancel the plan. Record or correct a contextual observation and
   inspect the pending clinical profile.
7. Return to **Canonical timeline** and select **Last seven days**.
   In **Personal Metabolic Intelligence**, choose the newest confirmed meal
   and select **Retrieve similar meals**. Compare up to three episodes on the
   meal-relative glucose chart, inspect their recorded nutrition and exact
   context, switch ranking profiles, and replay the saved evidence. If the
   exact historical measurements are unavailable in the loaded page, the
   comparison shows the pinned response summaries.
8. Under **Personalization**, register a fresh forecast pair and acknowledge
   custody with a different issued credential. Early outcome evaluation
   remains pending. Review a saved journal when authorized. A completed
   historical lifecycle belongs to the archived, labeled elapsed evidence
   rather than the live demo.
9. Generate the scoped research report, review unavailable protocol
   reasons and export through a fresh authorized request. Disconnect to
   clear the workspace.

## Functional coverage and remaining gates

- **V2-01:** Bounded date-filtered glucose history, marked gaps, provenance and
  synthetic import preview and commit are accessible. Actual device and
  market export evidence and live Abbott access remain external.
- **V2-02 and V2-03:** Historical reported delivery, plans, cancellation,
  revisions, product metadata and audited clinical setting lookup are
  accessible. Independently verified market products and real device
  delivery remain external. Profile approval follows existing clinician
  governance.
- **V2-04:** Optional pinned candidate, manual fallback, measured nutrition,
  historical corrections and scoped meal memory are connected. Portion
  fixtures remain review-only and memory associations require independent
  validation. External food and nutrition rights remain separate.
- **V2-05:** Context values, named scales, interval completeness, weight and
  corrections use existing contracts. Representative context effects
  require separate evidence.
- **V2-06:** The local enrolled scope, current access check, expiry,
  disconnect and denial handling are accessible. Consent changes follow
  the privileged study process. Production enrollment and identity remain
  external.
- **V2-07:** Evidence and deterministic unavailable states are shown.
  Numerical clinical simulation and active insulin estimation remain
  conditional on independent protocol approval.

The forecast, memory, journal and report panels keep their independent
release gates. Gate H and formal Milestones E, F and G remain open.
See the [engineering closure qualification](final-engineering-closure.md)
and [original demonstration guide](final-delivery/demonstration.md) for
historical evidence and the longer presentation sequence.
