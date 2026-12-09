"""Opt-in pytest measurements for the existing, disposable real-service qualification suite."""

import json
import os
import platform
import sys
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from functools import wraps
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from typing import Any

import psutil
import pytest
from sqlalchemy import Engine, event, text

# Timers overlap when the application invokes another measured operation.
# Each counter only sees statements issued in that invocation's execution context.
_sql_counters: ContextVar[tuple[list[int], ...]] = ContextVar("benchmark_sql", default=())
_samples: dict[str, list[tuple[float, float, int, int]]] = defaultdict(list)
_sizes: list[dict[str, int]] = []
_plans: list[dict[str, Any]] = []


def distribution(values: list[float]) -> dict[str, float | None]:
    ordered = sorted(values)

    def percentile(fraction: float, minimum: int) -> float | None:
        return (
            round(ordered[ceil(fraction * len(ordered)) - 1], 4)
            if len(ordered) >= minimum
            else None
        )

    return {
        "median": round(median(values), 4),
        "p95": percentile(0.95, 20),
        "p99": percentile(0.99, 100),
    }


def _count(*_: Any) -> None:
    for counter in _sql_counters.get():
        counter[0] += 1


def _timed(fn: Callable, label: str) -> Callable:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        name = label
        if label == "memory.retrieve":
            request = kwargs.get("query") if len(args) < 4 else args[3]
            profile = getattr(request, "retrieval_profile_version", None)
            if profile in {"structured-v1", "vector-v1", "hybrid-v1"}:
                name += "." + profile
        counter = [0]
        token = _sql_counters.set((*_sql_counters.get(), counter))
        start, cpu = perf_counter_ns(), process_time_ns()
        try:
            result = fn(*args, **kwargs)
        except Exception:
            name += ".raised"
            raise
        else:
            name += ".returned"
            return result
        finally:
            elapsed, spent = perf_counter_ns() - start, process_time_ns() - cpu
            _sql_counters.reset(token)
            _samples[name].append(
                (elapsed / 1e6, spent / 1e6, counter[0], psutil.Process().memory_info().rss)
            )

    return wrapper


def _storage(admin: Engine) -> dict[str, int]:
    with admin.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT count(*) AS audit_rows, "
                    "pg_total_relation_size('audit_events') AS audit_bytes, "
                    "pg_database_size(current_database()) AS db_bytes FROM audit_events"
                )
            )
            .mappings()
            .one()
        )
    return {key: int(value) for key, value in row.items()}


def _plan_nodes(plan: dict[str, Any]) -> list[dict[str, str]]:
    """Retain only operation and index names, excluding predicates and fixture identifiers."""
    summary = {"node": plan["Node Type"]}
    if "Index Name" in plan:
        summary["index"] = plan["Index Name"]
    return [summary, *(row for child in plan.get("Plans", []) for row in _plan_nodes(child))]


def _scoped_history_plan(case: Any, meals: int) -> dict[str, Any]:
    from t1d_api.db.session import authorize

    with case.database.sessions.begin() as session:
        authorize(session, case.scope, False)
        plan = session.execute(
            text(
                "EXPLAIN (FORMAT JSON) SELECT id FROM event_revisions "
                "WHERE study_id=:study AND patient_id=:patient ORDER BY event_time,id LIMIT 20"
            ),
            {"study": case.scope.study_id, "patient": case.scope.patient_id},
        ).scalar_one()
    return {
        "fixture_meals": meals,
        "scope": "ordered revision lookup",
        "nodes": _plan_nodes(plan[0]["Plan"]),
    }


@pytest.fixture(autouse=True)
def observe_disposable_suite(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    if not os.getenv("T1D_SERVICE_BENCHMARK") or "case" not in request.fixturenames:
        yield
        return
    from t1d_api.data.service import DataService
    from t1d_api.memory_service import MemoryService
    from t1d_api.milestone_d import router as milestone
    from t1d_api.personalization_store import PersonalizationJournal
    from t1d_api.synthetic_forecast import input_manifest, persistence
    from t1d_api.synthetic_forecast.persistence import ForecastPersistence

    methods = [
        (DataService, "history", "canonical.history"),
        (MemoryService, "rebuild", "memory.rebuild"),
        (MemoryService, "retrieve", "memory.retrieve"),
        (PersonalizationJournal, "history", "journal.history"),
        (ForecastPersistence, "capture", "forecast.capture"),
        (ForecastPersistence, "replay", "forecast.replay"),
        (ForecastPersistence, "export_evidence", "forecast.export"),
        (persistence, "reproduce_forecast", "artifact.reproduce"),
        (input_manifest, "prepare_manifest", "manifest.prepare"),
        (milestone, "confirm", "meal.confirm"),
        (milestone, "evidence_report", "research.report"),
        (milestone, "create_preview", "cgm.preview"),
        (milestone, "commit_preview", "cgm.commit"),
    ]
    for owner, method, name in methods:
        monkeypatch.setattr(owner, method, _timed(getattr(owner, method), name))
    # Read relation sizes in a separate admin session only around fixed-volume happy paths.
    case = request.getfixturevalue("case")
    measure_storage = request.node.originalname == "test_memory_canonical_reads_are_batched"
    before = _storage(case.admin) if measure_storage else {}
    event.listen(Engine, "before_cursor_execute", _count)
    try:
        yield
    finally:
        event.remove(Engine, "before_cursor_execute", _count)
        if measure_storage:
            after = _storage(case.admin)
            meals = int(request.node.callspec.params["meals"])
            _sizes.append(
                {
                    "fixture_meals": meals,
                    **{key: after[key] - value for key, value in before.items()},
                }
            )
            _plans.append(_scoped_history_plan(case, meals))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    path = os.getenv("T1D_SERVICE_BENCHMARK")
    if not path:
        return
    rows = {}
    for name, samples in sorted(_samples.items()):
        latency, cpu, queries, rss = map(list, zip(*samples, strict=True))
        rows[name] = {
            "calls": len(samples),
            "first_observed_ms": latency[0],
            "latency_ms": distribution(latency),
            "subsequent_latency_ms": distribution(latency[1:]) if len(latency) > 1 else None,
            "process_cpu_ms": distribution(cpu),
            "sql_statements": distribution(queries),
            "max_process_rss_at_return_bytes": max(rss),
            "calls_per_s_of_measured_work": 1000 * len(samples) / sum(latency),
        }
    result = {
        "scope": (
            "Disposable synthetic services. Metrics include SQL and required audit. "
            "First-observed includes fixture initialization effects."
        ),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "sqlalchemy": version("sqlalchemy"),
        "pytest_exit": exitstatus,
        "logical_cpu": os.cpu_count(),
        "physical_ram_bytes": psutil.virtual_memory().total,
        "storage_growth": _sizes,
        "scoped_index_plans": _plans,
        "operations": rows,
    }
    Path(path).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
