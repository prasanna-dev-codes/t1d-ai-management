"""Measure robustness of the frozen and contextual rankings on fictional histories."""

import argparse
import json
from dataclasses import replace
from functools import partial
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

import challenge
from evaluate_memory import K, order
from t1d_api import memory_service
from t1d_api.db.session import Scope
from t1d_api.memory_extension_evidence import select_historical_extensions
from t1d_memory.contracts import RetrievalRequest
from t1d_memory.episodes import build_episodes, foods_and_nutrients
from t1d_memory.evaluation import metrics
from t1d_memory.ranking import rank
from t1d_memory.synthetic import PATIENT, STUDY, cohort, meal

PROFILES = ("structured-v1", "observed-context-v1")


def seconds(call):
    start = perf_counter()
    result = call()
    return result, 1000 * (perf_counter() - start)


def stresses(case, scenario):
    if scenario == "original":
        return case
    if scenario == "unknown-food":
        return replace(case, query=replace(case.query, foods=("unknown-fictional-label",)))
    if scenario == "partial-query-context":
        return replace(case, query=replace(case.query, context=(None, case.query.context[1], None)))
    if scenario == "unknown-all-context":

        def stripped(row):
            return replace(row, context=(None, None, None))

        return replace(
            case,
            query=stripped(case.query),
            observed={k: stripped(v) for k, v in case.observed.items()},
        )
    raise ValueError("Unrecognized perturbation")


def withdrawn(person):
    def select(*args, **kwargs):
        return select_historical_extensions(*args, **(kwargs | {"approved_sources": set()}))

    # The original fixture generator feeds the actual production eligibility selector.
    with patch.object(challenge, "select_historical_extensions", side_effect=select):
        cases = challenge.history(person)
    if any(
        any(v is not None for v in row.context)
        for c in cases
        for row in [c.query, *c.observed.values()]
    ):
        raise ValueError("Withdrawn source supplied context")
    return cases


def with_unranked_stress(person):
    """Add an approved stress revision. The frozen rank inputs have no stress slot."""

    def select(committed, scope, **kwargs):
        activity = next(r for r in committed if r.record.payload.get("context_kind") == "activity")
        original = activity.record
        identity = original.identity + "-synthetic-stress"
        observation = original.model_copy(
            update={
                "id": challenge.identifier(identity + str(person)),
                "identity": identity,
                "payload": original.payload | {"context_kind": "stress", "identity": identity},
            }
        )
        return select_historical_extensions(
            [*committed, replace(activity, record=observation)], scope, **kwargs
        )

    with patch.object(challenge, "select_historical_extensions", side_effect=select):
        return challenge.history(person)


def summarize(cases, withdrawn_cases, with_stress):
    result = {}
    for profile in PROFILES:
        base = [order(c, profile) for c in cases]
        by = {}
        for name in (
            "original",
            "partial-query-context",
            "unknown-all-context",
            "unknown-food",
            "withdraw-context-source",
            "unranked-stress-added",
        ):
            if name == "withdraw-context-source":
                rows = withdrawn_cases
            elif name == "unranked-stress-added":
                rows = with_stress
            else:
                rows = [stresses(c, name) for c in cases]
            ratings = []
            latency = []
            overlap = []
            zero = 0
            exact = 0
            for orig, c in zip(base, rows, strict=True):
                ids, ms = seconds(partial(order, c, profile))
                if len(ids) != len(set(ids)):
                    raise ValueError("Duplicate episode in ranking")
                latency.append(ms)
                zero += not ids
                exact += orig == ids
                if orig or ids:
                    overlap.append(len(set(orig) & set(ids)) / len(set(orig) | set(ids)))
                ratings.append(metrics([str(k) for k in ids], set(map(str, c.primary)), K))
            by[name] = {
                "queries": len(rows),
                "abstained": zero,
                "coverage": 1 - zero / len(rows),
                "duplicate_episodes": 0,
                "identical_top3": exact,
                "mean_nonempty_top3_jaccard": mean(overlap),
                "mean_ndcg_at_3": mean(r["ndcg_at_k"] for r in ratings),
                "mean_precision_at_3": mean(r["precision_at_k"] for r in ratings),
                "median_rank_ms": median(latency),
                "max_rank_ms": max(latency),
            }
        result[profile] = by
    return result


def scale(count):
    anchor = meal(count)
    events = cohort(count) + [anchor]
    content = foods_and_nutrients(anchor)
    episodes, ms = seconds(lambda: build_episodes(events, anchor.event_time, STUDY, PATIENT)[0])
    times = []
    expected = None
    for i in range(12):
        pool = episodes if i % 2 == 0 else list(reversed(episodes))
        ranking, time = seconds(partial(rank, pool, *content, "structured-v1", K))
        ids = [e.episode_id for e in ranking]
        if i and ids != expected:
            raise ValueError("Unstable tie break under permutation")
        expected = ids
        times.append(time)
    labels = {str(e.id) for e in episodes if e.foods == content[0]}
    return {
        "events": len(events),
        "eligible_episodes": len(episodes),
        "response_window_minutes": 120,
        "episode_assembly_ms": ms,
        "rank_median_ms": median(times),
        "rank_max_ms": max(times),
        "metric_exact_food_overlap": metrics(list(map(str, expected)), labels, K),
        "ranking_repetitions": 12,
        "duplicate_returned": len(expected) - len(set(expected)),
    }


def projection_integrity():
    anchor = meal(10)
    original = cohort(10) + [anchor]
    cutoff = anchor.event_time
    stored, _ = build_episodes(original, cutoff, STUDY, PATIENT)
    query = RetrievalRequest(input_cutoff=cutoff, anchor_meal_id=anchor.id)
    scope = Scope(UUID(int=706), STUDY, PATIENT)
    service = memory_service.MemoryService(None, None)

    def eligible(events):
        with patch.object(memory_service, "load_episodes", return_value=(stored, cutoff)):
            inputs = service.ranking_inputs(None, scope, query, events)
        return {p.anchor_id for p in inputs.candidates}

    expected = eligible(original)
    duplicate = eligible(original + [original[0]])
    first = original[0]
    corrected = first.model_copy(
        update={"id": UUID(int=808080), "revision": 2, "data": meal(0, "synthetic.changed").data}
    )
    after = eligible(original + [corrected])
    rebuilt, _ = build_episodes(original + [corrected], cutoff, STUDY, PATIENT)
    conflict = original[1].model_copy(
        update={
            "id": UUID(int=606060),
            "source_chain": "contradictory-glucose",
            "data": dict(original[1].data, glucose_value="300"),
        }
    )
    conflict_episodes, _ = build_episodes(original + [conflict], cutoff, STUDY, PATIENT)
    return {
        "baseline_eligible": len(expected),
        "duplicate_input_same_membership": duplicate == expected,
        "stale_anchor_hidden": first.id not in after and corrected.id not in after,
        "rebuild_includes_corrected_only": corrected.id in {e.anchor_id for e in rebuilt}
        and first.id not in {e.anchor_id for e in rebuilt},
        "conflict_suppresses_episode": first.id not in {e.anchor_id for e in conflict_episodes},
        "stale_projection_remaining": len(after),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ids = range(5, 13)
    cases = [c for person in ids for c in challenge.history(person)]
    missing = [c for person in ids for c in withdrawn(person)]
    result = {
        "version": "synthetic-memory-robustness-v1",
        "reference": "146b677",
        "synthetic": True,
        "human_judgments": None,
        "heldout_perturbations": summarize(
            cases, missing, [c for person in ids for c in with_unranked_stress(person)]
        ),
        "scale": [scale(count) for count in (32, 128, 512)],
        "projection_reconciliation": projection_integrity(),
    }
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
