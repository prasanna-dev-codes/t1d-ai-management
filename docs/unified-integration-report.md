# Unified integration candidate

This is a controlled research integration candidate. Formal Milestone G
acceptance remains open. The application parent is
`24b6a9c4104cff590a1c3f84801ea54f4775ccbb`. The single stack merge
`b0bafa1cd157947aba689d71f547ef4bbcfeebb4` preserves original authorship
and ancestry. The shared ancestor was `4a9a73a`.

- PR #4 `4a9a73a..146b677` adds synthetic memory ranking and offline
  forecast, uncertainty, personalization and safety qualification.
  The compatible Phase 08 response guard is preserved alongside the
  newer authorized forecast export.
- PR #5 `146b677..4287e2a` adds pinned lock refreshes, offline artifact
  integrity, aggregate reliability evidence and disposable service and
  performance instrumentation.
- PR #6 `4287e2a..a5c2c6e` adds reproduction and delivery documentation.
- PR #7 `a5c2c6e..9b1dc9b` adds requirements, claims and independent audit
  evidence. Existing native temporary workspace containment resolves
  the POSIX-only path finding. Windows browser execution remains open.

The merge applied cleanly. The stack does not change the canonical
migration chain or generated public API schemas. The single head is
`0010_synthetic_forecast_receipts`. Offline artifacts do not select a
serving model. The portable audit and Windows guidance are retained with
their historical scope. See the [exact contribution guide](final-delivery/integration.md)
and [review inventory](../phases/research_qualification/advanced/integration/REVIEW.md).

## Runtime changes

Forecast capture and its in-transaction recheck read the existing 65-minute
feature window. Outcome evaluation reads from the first target minus
matching tolerance to the last target plus tolerance. Context and
readiness read the requested reporting window, up to seven days. Bounded
queries resolve the latest known revision through the existing scoped
identity/revision index. A moved or quarantined successor does not
resurrect a predecessor. Exact saved replay and expiry are unchanged.
New forecast canonical-input digests bind the bounded committed view.
Existing persisted digests are preserved.

The original full-history cap was addressed for meal-window rebuilding by the
[engineering closure candidate](final-engineering-closure.md). Dense history
still has explicit caps. An outbox-driven incremental consumer is open.
The public timeline retains its existing
keyset pagination and scope semantics.

The frontend discards stale previews and evidence on a conflict, reloads
authoritative records, and asks for review before a new submission.
Explicit authentication and permission failures clear the active session.
Browser-wide race acceptance across all mutations remains open.

## Bounded history measurements

One local disposable TimescaleDB 2.29/PostgreSQL 17 run on Apple silicon
with locked Python 3.12 dependencies and runtime RLS measured one call
per consumer per size. These include authorization and materialization.
They are individual timings in milliseconds.

| Readings | Duration | Forecast | Seven-day read |
| ---: | ---: | ---: | ---: |
| 2,016 | 7 days | 34.37 | 460.22 |
| 8,640 | 30 days | 12.86 | 505.38 |
| 25,920 | 90 days | 14.54 | 664.06 |
| 105,120 | 365 days | 33.45 | 692.40 |

The initial anti-join timed out under RLS. The first indexed version
resolved the bounded reads but the old full-history query timed out.
The final indexed lookup passed all four sizes, an explicit overflow
assertion, and a correction that moves a revision out of the window.
Dedicated repeated latency, memory and query-plan measurements remain
open. Archived offline and service distributions have their own scope.
[Existing performance evidence](../phases/research_qualification/advanced/system/README.md)

## Evidence compatibility

The original elapsed result is verified separately in the
[Cycle 2 terminal report](cycle2-terminal-qualification.md). No second
elapsed experiment was run. Exact saved forecast artifact, horizons,
outcome matching rules, journal transition rules and retention remain
unchanged. Because new capture now bounds the canonical digest domain,
the previous elapsed result does not qualify a new integrated execution.
The expanded Gate H exporter is exercised in the fast browser path.
Its complete elapsed terminal path and independent later outcome
monitoring remain unqualified.

See the [engineering closure qualification](final-engineering-closure.md) for the
latest evidence scope and open acceptance gates.
