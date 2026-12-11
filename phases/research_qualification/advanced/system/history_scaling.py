"""Bounded authored histories for measuring the production algorithms without a database."""

import argparse
import json
import os
import platform
from datetime import timedelta
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from uuid import UUID

import psutil
from service_metrics import distribution
from t1d_api.db.session import Scope
from t1d_api.memory_store import MAX_EVENTS_PER_KIND
from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.milestone_d.contracts import ImportInput
from t1d_api.milestone_d.imports import parse_csv
from t1d_api.synthetic_forecast.contracts import ForecastRequest
from t1d_api.synthetic_forecast.input_manifest import prepare_manifest, reproduce_forecast
from t1d_memory.contracts import Event
from t1d_memory.episodes import build_episodes, known_events
from t1d_memory.ranking import cosine, embed, rank
from t1d_memory.synthetic import PATIENT, START, STUDY, meal

DAYS = (1, 7, 30, 90, 365)
SCOPE = Scope(UUID(int=177), STUDY, PATIENT)


def history(days):
    """One five-minute trace, one confirmed meal and one foreign-scope event per day."""
    if days not in DAYS:
        raise ValueError("Use a prespecified synthetic workload size")
    events = []
    for index in range(days * 288):
        when = START + timedelta(minutes=index * 5)
        events.append(
            Event(
                id=UUID(int=1_000_000 + index),
                study_id=STUDY,
                patient_id=PATIENT,
                kind="cgm",
                source_chain=f"synthetic-cgm-{index}",
                revision=1,
                quality="accepted",
                event_time=when,
                available_at=when,
                data={
                    "sensor_status": "valid",
                    "quality_flags": (),
                    "glucose_unit": "mg/dL",
                    "glucose_value": Decimal(100 + index % 30),
                },
            )
        )
    glucose = tuple(events)
    for day in range(days):
        source = meal(day * 6, food=["food.idli", "food.dal", "food.chapati"][day % 3])
        events.append(source)
        events.append(
            source.model_copy(update={"patient_id": UUID(int=178), "id": UUID(int=5_000_000 + day)})
        )
    return events, glucose, glucose[-1].event_time


def measure(operation, repeats):
    clock, cpu, after = [], [], []
    process = psutil.Process()
    for _ in range(repeats + 1):
        t, c = perf_counter_ns(), process_time_ns()
        result = operation()
        elapsed, spent = perf_counter_ns() - t, process_time_ns() - c
        if result is None:
            raise ValueError("Expected a measured result")
        clock.append(elapsed / 1e6)
        cpu.append(spent / 1e6)
        after.append(process.memory_info().rss)
        del result
    return {
        "calls": len(clock),
        "first_ms": clock[0],
        "warm_latency_ms": distribution(clock[1:]),
        "warm_cpu_median_ms": round(median(cpu[1:]), 4),
        "warm_serial_calls_per_second": 1000 * repeats / sum(clock[1:]),
        "max_process_rss_after_call_bytes": max(after),
    }


def run_days(days):
    events, glucose, cutoff = history(days)
    pool, skipped = build_episodes(events, cutoff, STUDY, PATIENT)
    assert len(pool) == days and skipped == 0
    ref = pool[-1]
    eligible = pool[:-1]
    features = embed(ref.foods)
    vectors = {str(e.id): cosine(embed(e.foods), features) for e in eligible}
    graph = {
        str(e.id): len(set(e.foods) & set(ref.foods)) / len(set(e.foods) | set(ref.foods))
        for e in eligible
    }
    result = {
        "days": days,
        "target_cgm": len(glucose),
        "target_meals": days,
        "foreign_meals": days,
        "eligible_prior_episodes": len(eligible),
        "canonical_limit_per_kind": MAX_EVENTS_PER_KIND,
        "database_capture_scope": "within fixed row limit"
        if len(glucose) <= MAX_EVENTS_PER_KIND
        else "history limit exceeded",
        "operations": {},
    }
    operations = result["operations"]
    operations["in_memory_revision_selection"] = measure(
        lambda: known_events(events, cutoff, STUDY, PATIENT), 3
    )
    operations["in_memory_episode_rebuild"] = measure(
        lambda: build_episodes(events, cutoff, STUDY, PATIENT), 3
    )
    for profile in ("structured-v1", "vector-v1", "hybrid-v1"):
        operations[profile] = measure(
            lambda p=profile: rank(eligible, ref.foods, ref.nutrients, p, 5, vectors, graph), 20
        )
    if len(glucose) <= MAX_EVENTS_PER_KIND:
        data = MetabolicInputs(cutoff, glucose)
        request = ForecastRequest(input_cutoff=cutoff)

        def capture():
            return prepare_manifest(
                SCOPE,
                data,
                request,
                retention_policy_ref="synthetic-scaling",
                retention=timedelta(days=1),
                audit_reference=UUID(int=100),
            )

        manifest = capture()
        pinned = manifest.digest()
        operations["prepare_in_memory_manifest"] = measure(capture, 3)
        operations["reproduce_pinned_artifact"] = measure(
            lambda: reproduce_forecast(manifest, pinned), 20
        )
    csv = "measured_at,recorded_at,value,unit\n" + "\n".join(
        f"{e.event_time.isoformat()},{e.available_at.isoformat()},100,mg/dL" for e in glucose[-100:]
    )
    body = ImportInput(device="fixture", csv=csv)
    assert all(row.status == "accepted" for row, _ in parse_csv(body))
    operations["preview_parse_100_rows"] = measure(lambda: parse_csv(body), 20)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    document = {
        "protocol": "authored-system-scaling-v1",
        "days": [run_days(d) for d in DAYS],
        "platform": platform.platform(),
        "cpu": platform.processor(),
        "logical_cpu": os.cpu_count(),
        "physical_ram_bytes": psutil.virtual_memory().total,
        "python": platform.python_version(),
        "pydantic": version("pydantic"),
        "psutil": version("psutil"),
        "scope": (
            "CPU components only, with precomputed graph and vector scores. "
            "First call per size is process-warm. RSS at return is a lower bound on peak. "
            "Tail estimates require at least 20 or 100 warm calls."
        ),
    }
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(document, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
