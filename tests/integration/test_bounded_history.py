"""Exercise real PostgreSQL bounded reads as a single synthetic history grows."""

from datetime import datetime, timedelta
from statistics import median
from time import perf_counter
from uuid import UUID, uuid4

import psutil
import pytest
from sqlalchemy import text
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import MealInput
from t1d_api.db.repository import EventRepository
from t1d_api.memory_service import MemoryService
from t1d_api.memory_store import canonical_events, episode_canonical_events
from t1d_api.metabolic_inputs import MetabolicInputs, capture_metabolic_inputs
from t1d_api.synthetic_forecast.engine import FORECAST_LOOKBACK
from t1d_api.synthetic_forecast.persistence import ForecastPersistence
from t1d_memory.episodes import build_episodes

from .conftest import Case
from .test_personalization_journal import fixture_manifest, seed_windows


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
        meal_at = anchor - timedelta(days=days - 1)
        nutrients = {
            "carbohydrate_g": "30",
            "protein_g": "5",
            "fat_g": "2",
            "energy_kcal": "158",
            "reference_ref": "synthetic-food",
            "method_version": "1",
            "uncertainty_status": "unknown",
        }
        meal = MealInput.model_validate(
            {
                "source_event_ref": f"scale-meal-{days}",
                "event_time": meal_at,
                "provenance": {
                    "source_type": "synthetic",
                    "source_ref": "synthetic:fixture",
                    "source_version": "1",
                    "recorded_at": meal_at,
                },
                "status": "confirmed",
                "nutrition": nutrients,
                "components": [
                    {
                        "food_label": "idli",
                        "food_reference_id": "food.idli",
                        "portion_value": "100",
                        "portion_unit": "g",
                        "status": "confirmed",
                        "nutrition": nutrients,
                    }
                ],
            }
        )
        case.service.ingest(
            case.scope, case.principal, "meal", [meal], f"scale-meal-{days}", uuid4()
        )
        durations: list[list[float]] = [[], []]
        sampled_rss = []
        for _ in range(5):
            begin = perf_counter()
            forecast = capture_metabolic_inputs(
                case.database, case.scope, kinds=("cgm",), lookback=FORECAST_LOOKBACK
            )
            durations[0].append((perf_counter() - begin) * 1000)
            begin = perf_counter()
            week = capture_metabolic_inputs(
                case.database, case.scope, kinds=("cgm",), lookback=timedelta(days=7)
            )
            durations[1].append((perf_counter() - begin) * 1000)
            sampled_rss.append(psutil.Process().memory_info().rss)
        service = MemoryService(case.database)
        begin = perf_counter()
        rebuild = service.rebuild(case.scope, case.principal, uuid4())
        rebuild_ms = (perf_counter() - begin) * 1000
        assert rebuild.inserted == 1 and rebuild.tombstoned == 0
        with case.database.sessions.begin() as session:
            limited = episode_canonical_events(session, case.scope, week.cutoff)
            rebuilt = build_episodes(
                limited, week.cutoff, case.scope.study_id, case.scope.patient_id
            )
            assert len(rebuilt[0]) == (7, 30, 90, 365).index(days) + 1
            if days == 7:
                complete = canonical_events(session, case.scope, week.cutoff)
                assert rebuilt == build_episodes(
                    complete, week.cutoff, case.scope.study_id, case.scope.patient_id
                )
        forecast_samples, week_samples = durations
        print(
            f"CGM rows={size} n=5 forecast median/max={median(forecast_samples):.2f}/"
            f"{max(forecast_samples):.2f}ms week median/max={median(week_samples):.2f}/"
            f"{max(week_samples):.2f}ms rebuild ms={rebuild_ms:.2f} "
            f"sampled process RSS max={max(sampled_rss)}"
        )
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


@pytest.mark.integration
def test_bounded_capture_does_not_rewrite_existing_forecast(case: Case) -> None:
    # Authored earlier manifest uses the established fixture creation path.
    history = seed_windows(case, latest_age_seconds=15)
    legacy = fixture_manifest(case, history, case.scope, 0, "persistence-v1")
    service = ForecastPersistence(case.database, enable_synthetic=True)

    def stored_digest(identity: UUID) -> str:
        with case.admin.connect() as connection:
            digest: str = connection.execute(
                text("SELECT digest FROM forecast_manifests WHERE id=:id"), {"id": identity}
            ).scalar_one()
            return digest

    original = stored_digest(legacy)
    old = service.replay(case.scope, case.principal, legacy, uuid4())
    current, new = service.capture(case.scope, case.principal, uuid4())
    assert old != new
    assert service.replay(case.scope, case.principal, current, uuid4()) == new
    assert service.replay(case.scope, case.principal, legacy, uuid4()) == old
    assert stored_digest(legacy) == original
    with case.admin.connect() as connection:
        row = connection.execute(
            text("SELECT manifest FROM forecast_manifests WHERE id=:id"), {"id": current}
        ).scalar_one()
    bounded = row["inputs"]
    cutoff = datetime.fromisoformat(bounded["cutoff"])
    with case.database.sessions.begin() as session:
        eligible = canonical_events(
            session,
            case.scope,
            cutoff,
            kinds=("cgm",),
            include_quarantined=True,
            event_start=cutoff - FORECAST_LOOKBACK,
        )
    assert bounded["canonical_inputs_sha256"] == MetabolicInputs(cutoff, tuple(eligible)).digest()
    assert bounded["canonical_inputs_sha256"] != MetabolicInputs(cutoff, history.events).digest()
    assert len(bounded["readings"]) == 12
