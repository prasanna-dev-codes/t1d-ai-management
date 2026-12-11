# Integrated engineering closure candidate

Baseline `33ba9c4cb608538a4c0c6393cdb6943ec02c1c41` remains Archit's
independent-review reference. This change adds a terminal recovery fixture,
meal-window memory reads and stale-response controls. It adds no migration,
treatment rules, model changes, retention policy or new model-serving path.

## Database and memory

Fresh rebuild and retrieval collect canonical meal anchors and only the
source windows that can affect eligible episodes. Window predicates apply
to the latest known revision, including successors moved outside the window.
Overlapping windows are merged. Disjoint ranges use separate index scans
within each history query. Queries are bounded by 32 ranges, seven days of
combined span, and 5,000 rows per kind. A snapshot caps sourced records
at 50,000 and meal anchors at 1,000. Overflow fails explicitly.

The rebuild serializes same-patient publication before taking its database
cutoff, rechecks exact inputs at that cutoff and holds scoped source locks
on migration 0008 and later. The migration compatibility test also rebuilds
at 0003 before the source lock function exists. PostgreSQL remains the
canonical authority. Existing
vector and graph publication and watermark handling remain in place.
Repeated rebuild still reconstructs the eligible set. There is no outbox-driven
incremental projection consumer. The real test seeds 7, 30, 90 and 365 days of
five-minute readings with four accumulated confirmed meal anchors. The seven-day
fixture agrees with the trusted full reconstruction. This is sparse-meal
qualification, with dense-source limits and incremental updates still open.
See the exact qualification log for five samples per bounded consumer plus
one rebuild per size. Reported RSS is the maximum sampled process RSS,
without continuous peak instrumentation.

## Forecast and frontend

Historical manifest replay keeps its original digest. Fresh captures bind
the 65-minute canonical domain, verified separately against exact rows.
Default-off behavior, pinned artifacts, independent custody and expiry remain.

The workspace synchronously prevents duplicate operations before a disabled
fieldset can render. A scope reset aborts the old request and clears the
operation identity. A stale completion cannot clear a newer busy state.
Forecast and memory panels clear on expiry based on the existing contracts.
The focused Chrome fixture exercises repeated clicks, a 409 refresh and a
reordered old-patient response. The real-service Chrome test separately
exercises the canonical write, read and withdrawal path. Proactive
notification of remote revocation is unavailable until the next protected
request. Every mutation has not been independently raced in Chrome.

## Decisions

- **Cycle 2 A–F and I–K** retain their scoped synthetic qualification.
  G retains the historical reproduction-monitoring pass. H remains open
  for the integrated elapsed terminal lifecycle. Historical evidence is
  preserved under its tested commit.
- **Milestone G A–P** retains its [separate register](milestone-g-qualification.md).
  Memory, concurrency and terminal fixture evidence advance C, K and H
  within the scope of the tests. Formal Milestones E, F and G remain open.
  Milestone H entry remains pending.
- A clean locked installation and synthetic browser walkthrough support
  technical rehearsal. Final independent academic demonstration,
  representative research publication claims, clinical use and
  production readiness have separate requirements.
- The reviewed synthetic journal requires later reproduction monitoring.
  The adopted material does not define independent outcome scoring as a
  mandatory criterion for that existing synthetic monitor. That capability
  has no evidence and needs a reviewed contract if adopted separately.

[Terminal fixture and proposed elapsed run](integrated-terminal-qualification.md)
· [Independent review scope](independent-review-resolution.md)

## Gate H preflight follow-up

The withdrawal decision retains the existing consent-control and
scope-free rejection audit requirements. The targeted follow-up persists
both protected denial audits through the standard application path and
independently reconciles the terminal scenario inventory on database
restore. The fast fixture proves the pending-window preflight. The complete
positive lifecycle remains an elapsed verification item. Stable host power
and separate owner launch authorization are required. See the
[Gate H preflight](integrated-terminal-qualification.md).
