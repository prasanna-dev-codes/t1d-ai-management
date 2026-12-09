# Cycle 2 evidence acceptance checkpoint

## Governed synthetic forecast export

`POST /api/v1/patients/{patient_id}/synthetic-forecasts/{manifest_id}/evidence`
is an additive default-off route on the disposable synthetic service.
Supply the existing scoped principal and study header. The no-store response
binds the original forecast manifest, authoritative stored digest, exact
source versions, committed-view input digests, pinned artifact and profile,
feature and preprocessing versions, horizons, uncertainty method, expiry,
reproduced points, and both capture and export audit event identities.
The recorded result digest must match the independently rerun pinned artifact.

The visibility claim describes the stored membership of a verified online
fresh capture. The service takes a PostgreSQL MVCC view and validates that
capture before persisting the manifest. Export checks the original capture
audit and does not infer a historical database view from event or ingestion
times. The `issued_at` field records the original capture audit's database
insertion time. It is not an independent post-commit receipt. This distinction
matters when selecting the effective horizon for prospective scoring.
The export releases only after current consent, source locks, exact revision
membership, expiry, and required export audit pass in the release transaction.
It does not persist another copy or change the 24-hour expiry.

Existing Phase 05 payloads, persisted forecasts and journal history keep their
current contracts. The synthetic export checks present evidence at release.
It does not turn an exported file into a standing access grant. Keep exports
inside the authorized disposable study environment, with the same expiry and
withdrawal obligations. The export contains synthetic measurements. Audit
records contain identifiers and operational metadata.

## Acceptance status

- **A — BLOCKED.** The existing committed capture supplies CGM, meals,
  delivery and context. The feature-specific versioned representation and
  complete units, quality and uncertainty mappings remain open.
- **B — PASS for online fresh synthetic capture.** The release verifies
  persisted membership and matching capture audit, not arbitrary history.
- **C — PASS for the pinned synthetic artifact.** The same prediction and
  interval digest is verified by online replay and export.
- **D — BLOCKED.** The prospective evaluator still needs a receipt-aware
  adapter, independent outcome custody and an additive candidate binding.
- **E — BLOCKED.** Existing activation remains fixture-only. An
  observed-outcome qualification transition needs the new verified binding
  and must reject unsuccessful or incomplete reports.
- **F — BLOCKED.** The report now binds applicable CGM, delivery, product,
  meal and historical food and nutrient revisions per protocol with its
  capture digest and audit correlation. It labels uncertainty unqualified
  and settings unbound. The clinical-setting revision and full temporal and
  source provenance contract remain open.
- **G — BLOCKED.** The Chrome scenario now ties both forecast exports to
  the same registered candidate's baseline and candidate manifests, verifies
  the persisted capture/export audits for the same scope and actor, and
  confirms export denial after withdrawal. Outcome evaluation and independent
  lifecycle review are still absent from that lineage.
- **H — BLOCKED.** The Chrome fixture returns a machine-readable list of
  forecast and audit identities that the real database test checks. A full
  scenario evidence manifest still depends on D and G.
- **I — Regression gate.** See exact candidate test reports.
- **J — Publication gate.** See exact candidate hosted CI and recovery records.
- **K — PASS for classification.** Independent representative validation,
  artifact and data rights, separate long-term evidence retention approval,
  clinical review, production governance and the Windows qualification
  environment remain distinct from synthetic engineering.

## Forecast-to-evaluator integration boundary

The existing offline evaluator assumes a scheduled anchor with a CGM row
on that same instant and anchors nominal horizons to that opportunity.
A live database capture cutoff can lag the latest measurement. The export
does not alter either time or backdate committed availability to satisfy the
offline schema. The smallest next change is an additive evaluator input
version with separate scheduled opportunity, measurement anchor, input
cutoff, and independently custodied receipt, with exact target validation.
Then bind the recorded proof, distinct frozen candidate and baseline
identities, and later observed outcome revision set to one evaluated report.

The inspected application review tip from Archit was
`8538bc0188d4df44f9163554e6a126cc3b0231df`. Its additional Phase 08
release tests and UI changes were reviewed against the current export scope.
The offline qualification tips `dc290f68d2ec9f8b2367db2d485da5b05f33f81e`
and `8d2cb2a652059ca97d20da288a434d5a773b6474` exercise the separate offline
research packages. None supplies the governed export-to-journal bridge.
No whole workstream merge was performed.

Milestones E and F engineering remain open. Milestone G entry remains a
NO-GO on the unmet engineering criteria above.

## Reproduce the linked slice

Use the locked environment and disposable Chrome, PostgreSQL/TimescaleDB,
pgvector and Neo4j setup in [the engineering closure instructions](cycle2-engineering-closure.md).
Run `uv run --frozen --no-sync python scripts/run_memory_tests.py -k 'canonical_forecast_features or context_capture or milestone_d_browser'`.
The Chrome driver prints only synthetic forecast and audit identities. The
runner reconciles those identities against persisted scope, actor, action,
resource and outcome. The protocol report integration checks the audit
correlation against the persisted report action and verifies that intent
is excluded from delivery references. The meal form reuses one timestamp
for intake and recording when intake is left blank, avoiding a millisecond
race against the existing temporal validation.
