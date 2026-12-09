"""Deterministic synthetic histories. Fixture-only labels never enter ranking features."""

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from t1d_api.db.session import Scope
from t1d_api.memory_extension_evidence import ExtensionRevision, select_historical_extensions
from t1d_api.milestone_d.contracts import ContextInput, DeliveryInput, StoredRevision
from t1d_memory.contracts import Event, Nutrients
from t1d_memory.episodes import build_episodes, foods_and_nutrients, known_events

STUDY = UUID(int=7158)
PRODUCT = UUID(int=7160)
SOURCE = ("synthetic:memory-challenge", "1")
QUERY_INDICES = (0, 8, 13, 18, 23, 28)
MACROS = ((30, 8, 4), (24, 13, 7))
MENU = (("synthetic-grain-a", "synthetic-grain-b"), ("synthetic-pulse-a", "synthetic-pulse-b"))


@dataclass(frozen=True)
class Observation:
    foods: tuple[str, ...]
    nutrients: Nutrients
    context: tuple[float | None, ...]
    time: datetime


@dataclass
class Case:
    participant: int
    index: int
    query: Observation
    pool: list
    observed: dict[UUID, Observation]
    primary: set[UUID]
    secondary: set[UUID]
    flags: tuple[str, ...]


def identifier(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"synthetic-memory-challenge-v1/{key}")


def history(person: int) -> list[Case]:
    rng = random.Random(14200 + person)
    scope = Scope(study_id=STUDY, patient_id=UUID(int=7500 + person), actor_id=UUID(int=7119))
    events: list[Event] = []
    labels: dict[str, tuple[int, int, int]] = {}
    context: dict[str, tuple[float | None, ...]] = {}
    anchors = []
    flags: dict[str, list[str]] = {}

    def event(chain, kind, time, data, *, revision=1, delay=0):
        row = Event(
            id=identifier(f"{person}/{chain}/{revision}"),
            study_id=STUDY,
            patient_id=scope.patient_id,
            source_chain=chain,
            event_time=time,
            available_at=time + timedelta(minutes=delay),
            quality="accepted",
            kind=kind,
            revision=revision,
            data=data,
        )
        events.append(row)
        return row

    def add_anchor(index, time, extra=False):
        chain = f"meal-{index}" + ("-overlap" if extra else "")
        family, portion, day = rng.randrange(2), rng.randrange(2), rng.randrange(2)
        labels[chain] = family, portion, day
        flags[chain] = []
        food = rng.choice(MENU[family])
        grams = 100 + 50 * portion
        macro = [int(v * grams / 100) + rng.randrange(3) for v in MACROS[family]]
        carb, protein, fat = macro
        nutrition = dict(
            carbohydrate_g=carb,
            protein_g=protein,
            fat_g=fat,
            energy_kcal=4 * (carb + protein) + 9 * fat,
        )
        payload = dict(
            status="confirmed",
            components=[
                dict(
                    status="confirmed",
                    food_reference_id=food,
                    portion_value=grams,
                    portion_unit="g",
                )
            ],
            nutrition_records=[dict(scope="meal_total", **nutrition)],
        )
        event(chain, "meal", time, payload)
        if index % 7 == 3 and not extra:
            flags[chain].append("corrected_meal")
            revised = dict(
                nutrition, carbohydrate_g=carb + 2, energy_kcal=nutrition["energy_kcal"] + 8
            )
            event(
                chain,
                "meal",
                time,
                dict(payload, nutrition_records=[dict(scope="meal_total", **revised)]),
                revision=2,
                delay=180,
            )

        rows = []
        for field in ("delivery", "activity", "sleep"):
            recorded = time - timedelta(minutes=1)
            identity = chain + "-" + field
            values = dict(identity=identity, source=SOURCE[0], source_version=SOURCE[1])
            missing = rng.random() < 0.16
            if field == "delivery":
                planned = rng.random() < 0.21
                if planned:
                    flags[chain].append("planned_pen")
                if missing:
                    flags[chain].append("unknown_pen_quantity")
                values.update(
                    event_kind="planned" if planned else "reported_actual",
                    event_time=recorded.isoformat(),
                    product_revision=str(PRODUCT),
                    quantity=None if missing else 2 + day,
                    unit=None if missing else "U",
                    missing_reason="unknown" if missing else None,
                )
                kind = "delivery"
            else:
                hours = (6 + 2 * day) if field == "sleep" else 0.5
                if missing:
                    flags[chain].append("partial_" + field)
                values.update(
                    context_kind=field,
                    started_at=(recorded - timedelta(hours=hours)).isoformat(),
                    ended_at=None if missing else recorded.isoformat(),
                    completion="partial" if missing else "complete",
                    value=None if missing else (hours if field == "sleep" else day + 1),
                    unit_or_scale=None
                    if missing
                    else ("h" if field == "sleep" else "fixture_level"),
                    missing_reason="not_reported" if missing else None,
                )
                kind = "context"
            if rng.random() < 0.10:
                recorded = time + timedelta(hours=4)
                flags[chain].append("late_" + field)
            record = StoredRevision(
                id=identifier(f"{person}/{identity}"),
                kind=kind,
                identity=identity,
                revision=1,
                supersedes_id=None,
                actor_id=scope.actor_id,
                recorded_at=recorded,
                payload=values,
            )
            rows.append(ExtensionRevision(STUDY, scope.patient_id, record, SOURCE, "accepted"))
        evidence = select_historical_extensions(
            rows,
            scope,
            window_start=time - timedelta(hours=12),
            window_end=time,
            cutoff=time,
            approved_sources={SOURCE},
            approved_products={PRODUCT},
        )
        observed = {}
        for item in evidence:
            if isinstance(item.payload, DeliveryInput):
                if (
                    item.reference.classification == "delivered"
                    and item.payload.quantity is not None
                ):
                    observed["delivery"] = float(item.payload.quantity)
            elif isinstance(item.payload, ContextInput):
                if item.payload.completion == "complete" and item.payload.value is not None:
                    observed[item.payload.context_kind] = float(item.payload.value)
        context[chain] = tuple(observed.get(k) for k in ("delivery", "activity", "sleep"))
        return chain

    start = datetime(2020, 1, 2, 12, tzinfo=UTC) + timedelta(days=3 * person)
    for i in range(30):
        when = start + timedelta(days=i, minutes=(17 * i + 11 * person) % 90)
        key = add_anchor(i, when)
        anchors.append((key, when))
        if i % 11 == 4:
            add_anchor(i, when + timedelta(minutes=20), True)
            flags[key].append("overlap")
        slope = rng.choice((-2, -1, 1, 3, 4))
        for sample in range(11):
            if i % 13 == 6 and 2 <= sample <= 7:
                if sample == 2:
                    flags[key].append("missing_glucose")
                continue
            stamp = when + timedelta(minutes=sample * 15)
            value = 120 + slope * sample + person
            glucose = dict(glucose_unit="mg/dL", sensor_status="valid", glucose_value=value)
            event(f"cgm-{i}-{sample}", "cgm", stamp, glucose, delay=1)
            if i % 17 == 7 and sample == 3:
                flags[key].append("conflicting_glucose")
                event(
                    f"conflict-{i}", "cgm", stamp, dict(glucose, glucose_value=value + 20), delay=1
                )

    cases = []
    for i in QUERY_INDICES:
        chain, cutoff = anchors[i]
        known = known_events(events, cutoff, STUDY, scope.patient_id)
        anchor = next(e for e in known if e.kind == "meal" and e.source_chain == chain)
        food, nutrients = foods_and_nutrients(anchor)
        query = Observation(food, nutrients, context[chain], cutoff)
        pool, _ = build_episodes(events, cutoff, STUDY, scope.patient_id)
        revisions = {e.id: e.source_chain for e in known if e.kind == "meal"}
        observed, primary, secondary = {}, set(), set()
        for episode in pool:
            past = revisions[episode.anchor_id]
            observed[episode.id] = Observation(
                episode.foods, episode.nutrients, context[past], episode.start_at
            )
            if labels[past][:2] == labels[chain][:2]:
                secondary.add(episode.id)
                if labels[past][2] == labels[chain][2]:
                    primary.add(episode.id)
        cases.append(
            Case(person, i, query, pool, observed, primary, secondary, tuple(flags[chain]))
        )
    return cases
