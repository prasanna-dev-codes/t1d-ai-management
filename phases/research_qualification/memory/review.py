"""Prepare blinded sheets and score independent reviews."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from typing import Literal

from challenge import Observation, history
from evaluate_memory import PROFILES, K, order
from pydantic import BaseModel, ConfigDict, Field
from t1d_memory.episodes import canonical_hash
from t1d_memory.evaluation import metrics

DOMAINS = ("food", "nutrition", "context", "overall")
Decision = Literal["relevant", "unrelated", "insufficient"]


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pair_id: str
    food: Decision
    nutrition: Decision
    context: Decision
    overall: Decision
    rationale: str = Field(min_length=1, pattern=r"\S")


class Sheet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=1, pattern=r"\S")
    corpus_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    judgments: list[Judgment]


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def card(row: Observation) -> dict:
    return {
        "foods": row.foods,
        "units_g": row.nutrients.model_dump(mode="json", exclude={"energy_kcal"}),
        "reported_actual_pen_U": row.context[0],
        "activity_fixture_level": row.context[1],
        "completed_sleep_h": row.context[2],
        "fixture_time": row.time.isoformat(),
    }


def build() -> tuple[dict, dict]:
    cases = [next(c for c in history(p) if c.index == 8) for p in range(5, 9)]
    rng = random.Random(18304)
    pairs, ranks = [], {}
    for number, case in enumerate(cases, 1):
        query_id = f"Q{number:02}"
        identities = {}
        for episode in sorted(case.pool, key=lambda e: e.start_at):
            pair_id = f"B{rng.getrandbits(64):016x}"
            identities[episode.id] = pair_id
            pairs.append(
                {
                    "pair_id": pair_id,
                    "query_id": query_id,
                    "query": card(case.query),
                    "historical": card(case.observed[episode.id]),
                    "historical_glucose_mg_dl": episode.response.model_dump(mode="json"),
                    "overlapping_meal": "OVERLAPPING_MEAL" in episode.warnings,
                }
            )
        ranks[query_id] = {p: [identities[key] for key in order(case, p)] for p in PROFILES}
    rng.shuffle(pairs)
    return {"pairs": pairs, "corpus_digest": canonical_hash(pairs)}, ranks


def prepare(destination: Path) -> None:
    corpus, ranks = build()
    reviewer_dir, coord = destination / "reviewers", destination / "coordinator"
    for p in (reviewer_dir, coord):
        p.mkdir(parents=True, exist_ok=True)
    write(reviewer_dir / "cards.json", corpus)
    write(reviewer_dir / "response-schema.json", Sheet.model_json_schema())
    for i in (1, 2):
        ids = [p["pair_id"] for p in corpus["pairs"]]
        random.Random(8170 + i).shuffle(ids)
        write(
            reviewer_dir / f"reviewer-{i}.json",
            {
                "reviewer": "",
                "corpus_digest": corpus["corpus_digest"],
                "judgments": [
                    dict(
                        pair_id=key,
                        food=None,
                        nutrition=None,
                        context=None,
                        overall=None,
                        rationale="",
                    )
                    for key in ids
                ],
            },
        )
    write(coord / "rankings.json", {"corpus_digest": corpus["corpus_digest"], "ranks": ranks})
    (reviewer_dir / "instructions.md").write_bytes(
        Path(__file__).with_name("rubric.md").read_bytes()
    )


def read_sheet(path: Path, corpus: dict, expected: set[str]) -> tuple[str, dict[str, Judgment]]:
    sheet = Sheet.model_validate_json(path.read_bytes())
    if sheet.corpus_digest != corpus["corpus_digest"]:
        raise ValueError("Response from different corpus")
    rows = {r.pair_id: r for r in sheet.judgments}
    if len(rows) != len(sheet.judgments) or rows.keys() != expected:
        raise ValueError("All requested pairs must occur once")
    return sheet.reviewer.strip().casefold(), rows


def compare(first: Path, second: Path, adjudication: Path | None) -> dict:
    corpus, ranks = build()
    pairs = {p["pair_id"]: p["query_id"] for p in corpus["pairs"]}
    author1, sheet1 = read_sheet(first, corpus, set(pairs))
    author2, sheet2 = read_sheet(second, corpus, set(pairs))
    if author1 == author2:
        raise ValueError("Two independent reviewer identities required")
    needs = {
        key
        for key in pairs
        if any(getattr(sheet1[key], domain) != getattr(sheet2[key], domain) for domain in DOMAINS)
    }
    resolved = {}
    if adjudication:
        author3, resolved = read_sheet(adjudication, corpus, needs)
        if author3 in {author1, author2}:
            raise ValueError("Distinct adjudicator required")
    agreement = {}
    for dimension in DOMAINS:
        matrix = Counter(
            (getattr(sheet1[key], dimension), getattr(sheet2[key], dimension)) for key in pairs
        )
        agreement[dimension] = {
            "raw_agreement": sum(v for (a, b), v in matrix.items() if a == b) / len(pairs),
            "counts": {f"{a}/{b}": v for (a, b), v in sorted(matrix.items())},
        }
    report = {
        "corpus_digest": corpus["corpus_digest"],
        "pairs": len(pairs),
        "agreement": agreement,
        "disagreements": sorted(needs),
        "profile_metrics": None,
    }
    if needs and not adjudication:
        return report
    reports = {}
    for dim in DOMAINS:
        labels = {k: getattr(resolved.get(k, sheet1[k]), dim) for k in pairs}
        results = {p: [] for p in PROFILES}
        excluded = 0
        for query, profiles in ranks.items():
            pool = {k for k, q in pairs.items() if q == query}
            if any(labels[key] == "insufficient" for key in pool):
                excluded += 1
                continue
            relevant = {k for k in pool if labels[k] == "relevant"}
            for profile, ids in profiles.items():
                results[profile].append(metrics(ids, relevant, K))
        reports[dim] = {
            "queries_with_unresolved_evidence": excluded,
            "complete_queries": len(ranks) - excluded,
            "macro": {
                p: {key: sum(r[key] for r in rows) / len(rows) for key in rows[0]} if rows else None
                for p, rows in results.items()
            },
        }
    report["profile_metrics"] = reports
    return report


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="mode", required=True)
    setup = commands.add_parser("prepare")
    setup.add_argument("directory", type=Path)
    assess = commands.add_parser("compare")
    for key in ("first", "second", "output"):
        assess.add_argument(key, type=Path)
    assess.add_argument("--adjudication", type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.directory)
    else:
        write(args.output, compare(args.first, args.second, args.adjudication))


if __name__ == "__main__":
    main()
