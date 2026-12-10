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
2. Capture a synthetic forecast early while the 12 seeded five-minute
   readings remain fresh. Inspect all four intervals and release source
   details through the audited evidence action. Later, an exhausted
   freshness window produces a real abstention. A fresh synthetic five-minute
   stream is needed for another eligible capture.
3. Under **Glucose & import**, choose the existing
   `tests/fixtures/milestone-d/synthetic-libre-history.csv`. Use device
   `fictional-device`, **Synthetic Libre fixture** and timezone `UTC`.
   Review accepted, duplicate, conflict and quarantine counts before
   committing selected records. Select 2020-01-01 as a historical date range
   to inspect the imported rows, then clear the range.
4. Find **Synthetic grain bowl** under Food & meals, select its approved
   reference, enter weighed grams and explicit source, review the available
   and missing nutrients, then confirm. Load a historical measured meal into
   the correction form to show immutable revision handling. Use the optional
   image flow only with approved food-only photos.
5. Review the synthetic pen, record a self-report and a separate plan,
   then cancel the plan. Record or correct a contextual observation and
   inspect the pending clinical profile.
6. Retrieve similar episodes for a confirmed meal and replay the saved
   snapshot. Review observed coverage, similarity, missingness and exact
   source revisions.
7. Under **Personalization**, register a fresh forecast pair and acknowledge
   custody with a different issued credential. Early outcome evaluation
   remains pending. Review a saved journal when authorized. A completed
   historical lifecycle belongs to the archived, labeled elapsed evidence
   rather than the live demo.
8. Generate the scoped research report, review unavailable protocol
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
