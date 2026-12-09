# Cycle 2 elapsed-time qualification record

**Interim.** The online lifecycle needs genuine later measurements. This
record covers the bounded runner and its acceptance boundary. Consult the
protected run checkpoint for the current stage, exact cutoffs, receipts,
and completed assertions. Historical qualification remains in the
[previous closure record](cycle2-final-engineering-closure.md).

## Baseline and independent audit

The baseline was `ebcfe84fd495c6766c8e7e1ac7a662b263e1b8c8` with tree
`fa9963a095abeffd18786db37113a6d26f2ef2c5` and Alembic head
`0010_synthetic_forecast_receipts`. The application contracts and migration
are shared with that checkpoint. This change adds qualification tooling
and addresses the setup and native path findings in the
[independent audit at 9b1dc9b](https://github.com/prasanna-dev-codes/t1d-ai-management/blob/9b1dc9b1469f83929e3de8f34202ade17251657a/docs/pre-release-audit/defects.md).
Browser workspaces must be strict descendants of a resolved native temporary
root. The guard rejects drive/parent traversal and resolved symlink escapes.
Windows browser execution remains outstanding.

Archit's PRs #4–7 remain independent at
`146b677fdbc2203ddff17b5574e93eaf06e50693`,
`4287e2a2604cdb4f8c810d6b1077f50aec315ff3`,
`a5c2c6e8c89eb0d28710aa7c61aebf20f4ab33b5` and
`9b1dc9b1469f83929e3de8f34202ade17251657a`.
Defer bounded history and integrated stale-browser concurrency to the
unified integration candidate. Forecast imports, journal contracts,
scope and release semantics need regression checks at that combined tip.

## Frozen run and timing

The opt-in extension of `test_milestone_d_browser` freezes a canonical
five-minute engineered fixture before browser capture or scoring. The
seed stream is 100–111 mg/dL. The declared continuation increases by
one mg/dL at each of 24 actual five-minute offsets. The scenario writes a
hash of the immutable specification, matches existing candidate and
baseline artifact digests, and uses the same one study and patient.
Its positive target is an engineered linear scenario, with no
generalization claim. Candidate outputs never select or change the later
values. Post-commit receipts retain the authoritative original times.

The last target is capture plus 120 minutes. The existing matching window
closes 150 seconds later. The minimum earliest evaluation is therefore
122 minutes 30 seconds after the actual capture cutoff. Approval and
activation can follow a qualified independent report immediately.
The last twelve readings of the later stream occur from minute 65 to
minute 120 and are disjoint from the registered training windows.
At review time the last observation is still fresh. The current
monitor action requires this later reproducible candidate-profile
manifest. It has no independent monitoring outcome metrics, later receipt
requirement or separate review transition. Rollback follows the committed
monitor revision if the primary report qualifies. The original forecast
expiry is 24 hours and remains unchanged.

## Run and resume

Use the pinned isolated setup in the
[engineering checkpoint](cycle2-engineering-closure.md) with local Chrome,
approved ONNX test fixtures and the pinned PostgreSQL, TimescaleDB, pgvector
and Neo4j services. Use a fresh owner-only temporary run directory and a
disposable checkout. Set `T1D_ELAPSED_RUN` to the run directory and use
`python scripts/run_memory_tests.py -o addopts='' -k test_milestone_d_browser`.
The browser portion uses actual HTTP and persistent records in the test
database. Subsequent independent operations use the real FastAPI application
through its test client with distinct scoped principals. Synthetic actor
grants are for the disposable environment only.

`frozen.json` is written before capture. `progress.json` is replaced
atomically and contains the actual cutoff, earliest review, receipt
lineage, completed observation revisions, and, when present, evaluation
and journal lifecycle evidence. The runner waits without holding a
database transaction, uses idempotency keys, and stops on unexpected
failure. `scenario-evidence.json` records end-of-run assertions and
withdrawal only after database verification. Keep the process and Docker
services running on the host. A terminated disposable fixture may lose
its in-memory database. Its files remain inspection evidence but cannot
resume the same live scope after database loss. Preserve the interrupted
run and use a new scenario identity for a justified retry.

## Acceptance

- **A, B, C, F, I, J, K.** Verify unchanged runtime contracts and rerun the
  exact-candidate regression and publication checks. The preceding baseline
  evidence remains identified by its own SHA.
- **D.** Pending until the online evaluator completes the four actual
  slots, and the report and exact revisions are independently checked.
- **E.** Pending until authorized review and outcome-qualified activation
  commit against that report. An unsuccessful evaluation has a denial
  path and must remain unsuccessful.
- **G.** Pending until the same scope reaches monitoring, rollback,
  reporting, withdrawal and subsequent denial.
- **H.** Pending until database-verifiable terminal evidence exists.
  An atomic progress checkpoint is insufficient for H.

Cycle 2 and Milestones E and F remain open until D, E, G and H are proved.
Milestone G entry remains NO-GO pending this qualification and combined
integration testing. Representative validation, real-data and artifact
rights, independent clinical review, production retention and deployment
remain separate requirements.
