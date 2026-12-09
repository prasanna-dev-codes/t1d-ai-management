"""Exercise real PostgreSQL bounded reads as a single synthetic history grows."""

from datetime import timedelta
from time import perf_counter

import pytest
from sqlalchemy import text
from t1d_api.data.errors import DataError
from t1d_api.db.repository import EventRepository
from t1d_api.metabolic_inputs import capture_metabolic_inputs
from t1d_api.synthetic_forecast.engine import FORECAST_LOOKBACK

from .conftest import Case


@pytest.mark.integration
def test_bounded_cgm_history_through_one_year(case: Case) -> None:
    count = 0
    with case.admin.connect() as conn:
        anchor = conn.execute(text("SELECT clock_timestamp() - interval '20 seconds'")).scalar_one()
    for days in (7, 30, 90, 365):
        size = days * 288
        with case.admin.begin() as conn:
            conn.execute(
                text(
                    "WITH inserted AS (INSERT INTO event_revisions "
                    "(study_id,patient_id,kind,source_ref,source_version,source_event_ref,stream_ref,"
                    "revision,event_time,recorded_at,original_offset,provenance,content_digest,"
                    "quality_state,quality_flags) "
                    "SELECT :study,:patient,'cgm','synthetic:fixture','1','scale-'||sample,'scale',"
                    "1,:anchor - sample * interval '5 minutes',"
                    ":anchor - sample * interval '5 minutes',"
                    "'+00:00','{}',repeat('0',64),'accepted','[]' "
                    "FROM generate_series(CAST(:start AS integer),CAST(:stop AS integer)) sample "
                    "RETURNING id,event_time,study_id,patient_id) "
                    "INSERT INTO cgm_readings "
                    "(id,event_time,study_id,patient_id,glucose_value,glucose_unit,glucose_mmol_l,"
                    "conversion_version,device_ref,sensor_status) "
                    "SELECT id,event_time,study_id,patient_id,110,'mg/dL',6.105,'synthetic-v1',"
                    "'scale','valid' FROM inserted"
                ),
                {
                    "study": case.scope.study_id,
                    "patient": case.scope.patient_id,
                    "anchor": anchor,
                    "start": count,
                    "stop": size - 1,
                },
            )
        count = size
        begin = perf_counter()
        forecast = capture_metabolic_inputs(
            case.database, case.scope, kinds=("cgm",), lookback=FORECAST_LOOKBACK
        )
        forecast_ms = (perf_counter() - begin) * 1000
        begin = perf_counter()
        week = capture_metabolic_inputs(
            case.database, case.scope, kinds=("cgm",), lookback=timedelta(days=7)
        )
        week_ms = (perf_counter() - begin) * 1000
        print(f"CGM rows={size} forecast_ms={forecast_ms:.2f} week_ms={week_ms:.2f}")
        assert 12 <= len(forecast.events) <= 13
        assert 2014 <= len(week.events) <= 2016
        assert [row.id for row in forecast.events] == [
            row.id for row in week.events[-len(forecast.events) :]
        ]
        assert forecast.events[-1].event_time == anchor
    with pytest.raises(DataError, match="MEMORY_HISTORY_LIMIT"):
        capture_metabolic_inputs(case.database, case.scope, kinds=("cgm",))

    # Insert a successor moved outside the lower bound. An in-window ancestor
    # must disappear, while a cutoff predating the correction still sees it.
    with case.admin.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO event_revisions "
                "(study_id,patient_id,kind,source_ref,source_version,source_event_ref,stream_ref,"
                "revision,supersedes_id,event_time,recorded_at,original_offset,provenance,"
                "content_digest,quality_state,quality_flags) "
                "SELECT study_id,patient_id,kind,source_ref,source_version,"
                "source_event_ref,stream_ref,"
                "2,id,event_time-interval '2 days',recorded_at,original_offset,provenance,"
                "content_digest,'quarantined','[]' FROM event_revisions "
                "WHERE study_id=:study AND patient_id=:patient AND source_event_ref='scale-0'"
            ),
            {"study": case.scope.study_id, "patient": case.scope.patient_id},
        )
    with case.database.sessions.begin() as session:
        repo = EventRepository(session, case.scope)
        before = repo.history(
            "cgm", forecast.cutoff, 20, None, event_start=forecast.cutoff - FORECAST_LOOKBACK
        )
        cutoff = session.execute(text("SELECT clock_timestamp()")).scalar_one()
        after = repo.history("cgm", cutoff, 20, None, event_start=cutoff - FORECAST_LOOKBACK)
    assert forecast.events[-1].id in {row.id for row in before}
    assert forecast.events[-1].id not in {row.id for row in after}
