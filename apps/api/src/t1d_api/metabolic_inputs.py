"""Internal canonical inputs for research adapters in a fresh committed database view."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from t1d_memory.contracts import Event
from t1d_memory.episodes import canonical_hash

from t1d_api.data.schemas import Kind
from t1d_api.db.session import Database, Scope
from t1d_api.memory_snapshots import committed_cutoff
from t1d_api.memory_store import canonical_events


@dataclass(frozen=True)
class MetabolicInputs:
    cutoff: datetime
    events: tuple[Event, ...]

    def digest(self) -> str:
        return canonical_hash(
            {
                "schema": "canonical-metabolic-inputs-v2",
                "cutoff": self.cutoff.isoformat(),
                "events": [event.model_dump(mode="json") for event in self.events],
            }
        )


def capture_metabolic_inputs(
    database: Database,
    scope: Scope,
    *,
    kinds: tuple[Kind, ...] = ("meal", "cgm", "insulin", "activity"),
    lookback: timedelta | None = None,
) -> MetabolicInputs:
    """Read scoped revisions without accepting an arbitrary historical cutoff.

    This internal capture is transient. A consumer must persist any replay
    manifest it needs and recheck current consent and source approval before release.
    """
    if lookback is not None and lookback <= timedelta(0):
        raise ValueError("Capture lookback must be positive")
    with database.sessions.begin() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        cutoff = committed_cutoff(session)
        events = canonical_events(
            session,
            scope,
            cutoff,
            include_quarantined=True,
            kinds=kinds,
            event_start=cutoff - lookback if lookback is not None else None,
        )
    return MetabolicInputs(cutoff, tuple(events))
