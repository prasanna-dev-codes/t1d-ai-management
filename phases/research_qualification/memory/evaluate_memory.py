"""Execute the predeclared comparison. No patient data or application writes."""

import argparse
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from time import perf_counter

from challenge import Case, Observation, history
from t1d_memory.benchmark import clustered_interval
from t1d_memory.episodes import canonical_hash
from t1d_memory.evaluation import metrics
from t1d_memory.ranking import cosine, embed, nutrient_similarity, rank

FROZEN = ("structured-v1", "vector-v1", "hybrid-v1")
ALTERNATIVES = ("food-nutrition-v1", "observed-context-v1", "missingness-aware-v1", "recency-v1")
PROFILES = FROZEN + ALTERNATIVES
K = 3


def overlap(query: Observation, candidate: Observation) -> float:
    left, right = set(query.foods), set(candidate.foods)
    return len(left & right) / len(left | right)


def candidate_score(query: Observation, candidate: Observation, profile: str) -> float:
    if profile not in ALTERNATIVES:
        raise ValueError("Unsupported experimental profile")
    terms = [nutrient_similarity(query.nutrients, candidate.nutrients), overlap(query, candidate)]
    if profile != "food-nutrition-v1":
        joint = [
            (a, b)
            for a, b in zip(query.context, candidate.context, strict=True)
            if a is not None and b is not None
        ]
        matches = sum(a == b for a, b in joint)
        if profile != "observed-context-v1":
            terms.append(matches / len(query.context))
        elif joint:
            terms.append(matches / len(joint))
    if profile == "recency-v1":
        days = (query.time - candidate.time).total_seconds() / 86400
        if days < 0:
            raise ValueError("Future candidate")
        terms.append(1 / (1 + days))
    return statistics.mean(terms)


def order(case: Case, profile: str) -> list:
    if profile in FROZEN:
        vectors, graph = {}, {}
        if profile != "structured-v1":
            vector = embed(case.query.foods)
            vectors = {
                str(key): cosine(vector, embed(row.foods)) for key, row in case.observed.items()
            }
        if profile == "hybrid-v1":
            graph = {str(key): overlap(case.query, row) for key, row in case.observed.items()}
        return [
            r.episode_id
            for r in rank(
                case.pool, case.query.foods, case.query.nutrients, profile, K, vectors, graph
            )
        ]
    return sorted(
        case.observed,
        key=lambda key: (
            -candidate_score(case.query, case.observed[key], profile),
            -case.observed[key].time.timestamp(),
            key.int,
        ),
    )[:K]


def digest(cases: list[Case]) -> str:
    return canonical_hash(
        [
            {
                "participant": case.participant,
                "anchor_index": case.index,
                "query": {
                    "time": case.query.time.isoformat(),
                    "food": case.query.foods,
                    "nutrients": case.query.nutrients.model_dump(mode="json"),
                    "context": case.query.context,
                },
                "history": sorted((str(key), row.context) for key, row in case.observed.items()),
                "primary": sorted(map(str, case.primary)),
                "secondary": sorted(map(str, case.secondary)),
            }
            for case in cases
        ]
    )


def compare(cases: list[Case]) -> dict:
    groups = [str(c.participant) for c in cases]
    output = {
        "queries": len(cases),
        "participants": len(set(groups)),
        "sha256": digest(cases),
        "pools": sum(len(c.pool) for c in cases),
        "without_primary_match": sum(not c.primary for c in cases),
        "without_history": sum(not c.pool for c in cases),
        "profiles": {},
    }
    baseline = []
    for profile in PROFILES:
        scores = defaultdict(list)
        latency, duplicates, coverage = [], 0, 0
        for case in cases:
            start = perf_counter()
            ids = order(case, profile)
            latency.append(1000 * (perf_counter() - start))
            duplicates += len(ids) - len(set(ids))
            coverage += bool(ids)
            for target, labels in (("primary", case.primary), ("secondary", case.secondary)):
                for metric, value in metrics(list(map(str, ids)), set(map(str, labels)), K).items():
                    scores[target + "_" + metric].append(value)
        ndcg = scores["primary_ndcg_at_k"]
        if profile == FROZEN[0]:
            baseline = ndcg
        deltas = [x - y for x, y in zip(ndcg, baseline, strict=True)]
        subsets = {
            "all_context_known": [
                i for i, c in enumerate(cases) if all(x is not None for x in c.query.context)
            ],
            "missing_context": [
                i for i, c in enumerate(cases) if any(x is None for x in c.query.context)
            ],
        }
        output["profiles"][profile] = {
            "metrics": {key: statistics.mean(rows) for key, rows in scores.items()},
            "participant_ndcg_deltas": {
                g: statistics.mean(x for x, p in zip(deltas, groups, strict=True) if p == g)
                for g in sorted(set(groups))
            },
            "paired_primary_ndcg_minus_structured": clustered_interval(deltas, groups),
            "primary_ndcg_by_known_context": {
                key: {
                    "queries": len(ids),
                    "mean": statistics.mean(ndcg[i] for i in ids) if ids else None,
                }
                for key, ids in subsets.items()
            },
            "coverage": coverage / len(cases),
            "abstentions": len(cases) - coverage,
            "duplicate_results": duplicates,
            "latency_ms_median": statistics.median(latency),
            "latency_ms_p95_nearest_rank": sorted(latency)[math.ceil(0.95 * len(latency)) - 1],
        }
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = [case for p in range(1, 13) for case in history(p)]
    result = {
        "version": "synthetic-memory-comparison-v1",
        "k": K,
        "development": compare([c for c in cases if c.participant <= 4]),
        "held_out": compare([c for c in cases if c.participant > 4]),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
