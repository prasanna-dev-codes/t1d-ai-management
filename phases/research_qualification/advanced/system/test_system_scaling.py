from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from history_scaling import SCOPE, history
from t1d_api.data.errors import DataError
from t1d_api.memory_store import MAX_EVENTS_PER_KIND, canonical_events
from t1d_memory.episodes import build_episodes
from t1d_memory.synthetic import PATIENT, STUDY


def test_synthetic_day_and_foreign_history_are_counted_separately():
    records, cgm, cutoff = history(1)
    episodes, skipped = build_episodes(records, cutoff, STUDY, PATIENT)
    assert (len(records), len(cgm), len(episodes), skipped) == (290, 288, 1, 0)
    assert episodes[0].patient_id == PATIENT
    assert all(r.source_chain.startswith("synthetic-") for r in cgm)
    with pytest.raises(ValueError):
        history(0)


def test_over_limit_query_withholds_everything_before_materialization():
    # The repository paginates with one lookahead row. Exercise the adapter boundary.
    with patch("t1d_api.memory_store.EventRepository") as repository:
        repository.return_value.history.return_value = [None] * (MAX_EVENTS_PER_KIND + 1)
        with pytest.raises(DataError, match="MEMORY_HISTORY_LIMIT") as err:
            canonical_events(None, SCOPE, datetime.now(UTC), kinds=("cgm",))
        assert err.value.status == 503
        assert repository.return_value.history.call_args.args[2] == MAX_EVENTS_PER_KIND
