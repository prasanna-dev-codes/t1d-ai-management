# Synthetic personalization journal

Enable `enable_synthetic_personalization` explicitly on an isolated test app
with a disposable database. The Milestone D browser additionally requires
`T1D_ENABLE_PERSONALIZATION_UI=1`. Existing forecast opt-ins are required to
capture forecast manifests from the browser.

A scoped actor registers two audited manifests for the same exact observations.
The baseline is the pinned persistence profile. The candidate uses a distinct
profile of the same synthetic artifact. The journal records both frozen
bindings, the feature/preprocessing and protocol versions, exact source
revisions and versions, the trusted registration actor and database time.
Seven days of data does not establish readiness.

The scoped API under `/api/v2/patients/{patient}/synthetic-personalization`
accepts registration at the collection. GET by candidate UUID reads its
append-only history. POST to `/{identity}/transitions` applies a transition
using the expected revision. An independent authorized actor supplies their
own audited forecast manifest for a strictly later, non-overlapping window.
The service verifies reproducible output. A different authorized actor reviews
it. Approval permits that reviewer to mark the fixture active, record a
rollback reason, or retire an inactive candidate. Monitoring binds later
audited evidence under the same eligible artifact. The journal identifies
observed outcome metrics as unavailable. A replay check is engineering
evidence for the fixture, with independent clinical qualification unavailable.

Activation does not feed model selection, forecast serving or settings
updates. The browser shows the frozen baseline, evaluation and reviewer
identities, lifecycle revisions, monitoring counts and rollback and retirement
state. Synthetic test credentials use the existing trusted principal boundary.

Each release checks current scope, consent and the sorted exact source union,
then checks the original manifest and its successful capture audit. The
transaction includes the journal append and required audit. Withdrawal,
expiry or digest mismatch can withhold a journal whose observations are no
longer eligible. Journal rows are append-only, and the runtime has no UPDATE
or DELETE grant. This scope uses a disposable database. Journal retention and
physical cleanup for production data remain outside the approved policy.

`0009_personalization_journal` succeeds `0008_scoped_source_locks`. Downgrade
refuses to drop a populated journal. The migration does not alter existing
forecast manifests, Phase 05 snapshots, consent or source records.
