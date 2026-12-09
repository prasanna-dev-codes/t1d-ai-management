# Canonical history capacity

`apps/api/src/t1d_api/memory_store.py::canonical_events` makes one unpaged history request per selected kind with a limit of 5,000. `db/repository.py::EventRepository.history` scopes by study, patient and kind, filters availability by cutoff, selects the latest known revision for each source/stream/event, then filters event time and quarantine. Results are ordered by event time and revision ID with a limit-plus-one sentinel. The adapter raises HTTP 503 `MEMORY_HISTORY_LIMIT` at 5,001 before final materialization or release. It deliberately bounds resource use. It neither rejects ingestion nor returns silently truncated evidence. Materialization batches at 500. The extension reader has a separate 5,000-revision guard and memory has a 1,000-episode cap.

| Continuous five-minute history | Readings | Existing full capture |
|---|---:|---|
| 7 days | 2,016 | Fits CGM cap |
| 30 days | 8,640 | Refused |
| 90 days | 25,920 | Refused |
| 365 days | 105,120 | Refused |

Affected consumers include memory rebuild and fresh retrieval in `memory_service.py`, metabolic input selection, context/protocol capture and forecast persistence. Replay should resolve exact pinned evidence under current authorization and must never substitute a bounded fresh capture for an older snapshot. Public paged history and ingestion are distinct paths. Some revalidation paths intentionally repeat reads before release.

**Implementation for Prasanna.** Extend the existing repository query with explicit per-consumer lower bounds. Apply them to the selected revision after rank selection, so a corrected, moved or quarantined record cannot resurrect its predecessor. Index scoped lookups and measure plans before committing an index migration. Forecasts need only the declared feature and coverage window (including the longest lag and any pre-window dependencies); context/protocol reports need their declared reporting window and applicable metadata revisions. Version these bounds in capture lineage and retain the original rules for legacy replay. Raw timelines and long historical research need ordered keyset pages, bound to a fixed authorized view/version and cutoff for consistent evidence. Reject invalid or mismatched cursor state.

Memory needs a broad candidate index, with local pre/post-meal reading windows for individual episodes. Backfill ordered bounded segments with overlapping dependency windows and deduplicated anchor revisions. Consume the existing outbox incrementally, rebuilding affected episodes on corrected event time, food/context change or CGM overlap. Track a projection watermark. Publish changes atomically and revalidate consent, approval and pinned revisions at release, including after a withdrawal. With stale, partial or unverifiable projections return unavailable, or document a smaller supported query window. Cap lookback, page size, total pages, workflow duration and concurrent rebuilds. Keep the existing full-capture guard.

**Verification.** The existing authored boundary test reproduced refusal with two focused scaling tests passing. Add database regressions at 5,000/5,001 and for 7/30/90/365-day histories, tied timestamps across pages, late commit, correction moving across a lower bound, source and consent withdrawal between pages, and stable exact snapshot replay. No runtime patch was needed to isolate this investigation.

[Scaling evidence](../../phases/research_qualification/advanced/system/README.md)
