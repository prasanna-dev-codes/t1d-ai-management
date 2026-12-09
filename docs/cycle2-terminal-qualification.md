# Cycle 2 terminal elapsed-time qualification

## Evidence and scope

The existing run exited 0. It completed in 2:02:43 and persisted all 24
scheduled observations. The elapsed run tested
`3d35dfc9f4a3a128b0147640f90d2d83b50a629d`, tree
`aa7e1b1e885c868d3fab4c2ddd83efcb42a5f4cf`. The previous published
interim candidate was `2622b85f96314931cabaf427eb350f6bc88e107c`.
The migration remains `0010_synthetic_forecast_receipts`. No second
elapsed-time run was executed. The
[interim record](cycle2-definitive-closure.md) describes the frozen design.

The timestamps below are actual December 2026 service clocks,
shown in IST. Paired capture cut off on December 9 at 22:33:29.865000.
The independent export acknowledgments were recorded at 22:33:29.937589
and 22:33:29.973584, before the first nominal target. The original capture
and export audit insertion times, committed-release observation, and
receipt time remain distinct. The four target instants on the same
five-minute stream were 23:03:29, 23:33:29, 00:03:29, and 00:33:29
(displayed to the second). Outcome capture at 00:35:59.888488 on
December 10 followed the 150-second matching window. It used four exact
later canonical revisions. No target was unmatched. The caller-declared
opportunity was not independently preregistered.

## Independent comparison

The verifier starts from the protected frozen recipe, reloads the exact
artifact, independently reconstructs the paired predictions and interval
widths, and recomputes metrics from the frozen values of 117, 123, 129,
and 135 mg/dL. Both the terminal report and the harness's prior recomputation
agree. These are four points from one engineered slope fixture.

- Persistence baseline `persistence-v1` had MAE 15.0000 mg/dL, RMSE
  16.4317 mg/dL, bias −15.0000 mg/dL, 4/4 interval coverage and mean
  interval width 52.5715 mg/dL.
- Candidate `linear-v1` had MAE 0.0524 mg/dL, RMSE 0.0524 mg/dL, bias
  +0.0524 mg/dL, 4/4 interval coverage and mean interval width 55.3532 mg/dL.
- The candidate satisfied the unchanged engineering threshold. This
  fixture cannot establish representative performance, interval calibration,
  low-glucose detection, or clinical usability.

## Custody, journal and withdrawal

The pre-outcome PostgreSQL dump was independently restored in a disposable
container. The verifier reconciles both forecast manifests, their stored
digests, custody audit records and receipt clocks, as well as the original
candidate registration. The terminal harness checked the later journal
rows and their success audit events against the live database before
teardown. Four scoped actor identities were distinct and remained bound
to submission, custody, evaluation and review.

The journal recorded registration (revision 1), independent evaluation (2),
independent approval (3), outcome-qualified synthetic activation (4),
monitoring (5), and rollback (6). Evaluation committed at 00:36:00.003595 IST. Activation committed at 00:36:00.174363, monitoring at
00:36:00.263385, and rollback at 00:36:00.299781 IST. Monitoring references
a separately reproduced manifest using a later 12-reading input window
disjoint from the registered input window. That window lies inside the
initial forecast outcome observation period. It did not establish a
second independently custodied and scored monitoring opportunity.
No serving model or clinical setting was activated.

The Chrome withdrawal pass verified denial of forecast export and outcome
evaluation. The harness checked the revoked consent row and confirmed
that no successful export audit was added. The consent flag was inserted
by the disposable fixture. The terminal export does not carry a dedicated
withdrawal audit event or the full denied-request audit rows. The live
database was disposed by the test runner. The saved dump precedes outcome
evaluation, so later database assertions are supported by the exact
harness execution and exported results rather than a restorable terminal
database.

## Acceptance register

- **A — PASS.** Existing canonical feature and missingness semantics.
- **B — PASS.** Governed export and exact persisted custody references.
- **C — PASS.** Pinned reproduction and independently reconstructed metrics.
- **D — PASS.** Four genuinely elapsed committed outcome slots, distinct
  evaluator, persisted report digest and all original synthetic thresholds.
- **E — PASS.** Independent approval and outcome-qualified synthetic journal
  activation under the actual lifecycle with protected audit.
- **F — PASS.** Non-numerical protocol evidence and explicit unavailability
  remain unchanged.
- **G — PASS for the current approved application lifecycle.** The same
  scope reached reproduction monitoring, rollback, reporting, withdrawal
  and denial. Independent later outcome monitoring is outstanding and
  cannot be inferred from either the monitor or rollback row.
- **H — BLOCKED for the full original manifest requirement.** A terminal
  manifest exists and its core lineage passed the database-backed test and
  independent verification. It omits a complete canonical food, delivery,
  context and memory inventory, exact research-report and withdrawal or
  denial audit rows, and terminal database recovery. Its top-level run
  identifier was separately generated. The original frozen identifier is
  bound by the hash in the lifecycle payload and the matching study,
  patient and four actor identities.
- **I — Regression gate.** Consult the exact publication test logs.
- **J — Publication gate.** Consult the exact publication CI runs.
- **K — PASS.** Offline model research, Windows browser execution,
  representative validation, independent clinical review, and production
  governance remain separate.

**Cycle 2 engineering closure remains blocked on the complete H evidence
contract.** Milestone E's synthetic pipeline is exercised. Milestone F's
current journal lifecycle is exercised, with independent later outcome
monitoring unqualified. Neither is accepted as a closed milestone under
the complete Cycle 2 gate. Milestone G remains NO-GO under that gate and
requires combined qualification of the unmerged workstreams. Clinical use
and production deployment remain unapproved.

The new harness exports scoped revision and audit inventories before teardown
and preserves exact post-withdrawal HTTP correlation IDs. Its fast browser
path exercises the export. The expanded terminal payload still needs
qualification with a completed lifecycle. Missing historical rows cannot
be recovered from this completed run. Independent monitoring metrics need a
separate later paired opportunity, receipt custody and later outcomes
under a reviewed monitoring contract. Neither gap warrants repeating the
already completed initial two-hour observation window.

## Reproduce verification without replaying elapsed time

Keep the synthetic evidence package owner-only. From the checkout:

```sh
python3 scripts/verify_cycle2_elapsed.py "$PROTECTED_EVIDENCE_DIRECTORY" \
  apps/api/src/t1d_api/synthetic_forecast/artifacts/synthetic-bb37755674b5bf201c7013cc71328bbc92e0b26d28bccc79385d36d8ea67c800.json
```

The verifier reads the saved evidence and restored initial custody extract.
It does not start a model, database, scheduler, or second elapsed run.
