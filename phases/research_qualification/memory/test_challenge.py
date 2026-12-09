import json
from dataclasses import replace
from datetime import timedelta

import pytest
import review
from challenge import history
from evaluate_memory import PROFILES, compare, digest, order
from pydantic import ValidationError


@pytest.fixture(scope="module")
def cases():
    return history(1)


def test_fixture_integrity_and_reproducibility(cases):
    assert digest(cases) == digest(history(1))
    assert digest(cases) != digest(history(2))
    cold, eighth, *later = cases
    assert cold.pool == []
    # Meal 6 has large glucose gaps and meal 7 conflicting sensors.
    chains = [
        next(s.source_chain for s in ep.sources if s.id == ep.anchor_id) for ep in eighth.pool
    ]
    assert "meal-6" not in chains and "meal-7" not in chains
    overlap = next(
        ep
        for ep in eighth.pool
        if any(s.source_chain == "meal-4" and s.id == ep.anchor_id for s in ep.sources)
    )
    assert "OVERLAPPING_MEAL" in overlap.warnings
    assert any(
        s.source_chain == "meal-3" and s.revision == 2 for e in eighth.pool for s in e.sources
    )
    assert cold.query.context == (3.0, None, 8.0)
    assert "late_activity" in cold.flags
    assert "planned_pen" in eighth.flags and eighth.query.context[0] is None
    assert later[1].query.context[2] is None and "partial_sleep" in later[1].flags
    for case in cases:
        assert case.primary <= case.secondary <= case.observed.keys()
        assert all(
            ep.end_at <= case.query.time and ep.available_at <= case.query.time for ep in case.pool
        )
        assert len({ep.start_at for ep in case.pool}) == len(case.pool)


@pytest.mark.parametrize("profile", PROFILES)
def test_targets_and_future_responses_never_change_ranking(cases, profile):
    case = cases[-1]
    modified = [
        ep.model_copy(
            update={
                "response": ep.response.model_copy(
                    update=dict(minimum=70, maximum=250, first=100, last=225)
                )
            }
        )
        for ep in case.pool
    ]
    before = order(case, profile)
    assert before == order(replace(case, pool=modified, primary=set(), secondary=set()), profile)
    assert len(before) == len(set(before)) == 3


def test_compare_counts_empty_histories_and_missingness(cases):
    result = compare(cases)
    assert result["queries"] == 6
    for profile in result["profiles"].values():
        assert profile["abstentions"] == 1
        assert profile["duplicate_results"] == 0
        assert profile["coverage"] == pytest.approx(5 / 6)
        assert profile["primary_ndcg_by_known_context"]["missing_context"]["queries"] > 0


def test_recency_rejects_future_inputs(cases):
    from evaluate_memory import candidate_score

    query = cases[-1].query
    with pytest.raises(ValueError, match="Future"):
        candidate_score(query, replace(query, time=query.time + timedelta(days=1)), "recency-v1")


def test_real_blinded_packet_has_no_ranks_or_judgments(tmp_path):
    review.prepare(tmp_path)
    left, right = [
        json.loads((tmp_path / "reviewers" / f"reviewer-{i}.json").read_text()) for i in (1, 2)
    ]
    cards = json.loads((tmp_path / "reviewers" / "cards.json").read_text())
    assert left["corpus_digest"] == right["corpus_digest"] == cards["corpus_digest"]
    assert len(cards["pairs"]) == 28
    assert len({p["query_id"] for p in cards["pairs"]}) == 4
    assert left["judgments"] != right["judgments"]
    assert not any("rank" in key or "label" in key for p in cards["pairs"] for key in p)
    assert all(j["overall"] is None for j in left["judgments"])
    with pytest.raises(ValidationError):
        review.Sheet.model_validate(left)


def test_review_validation_and_indeterminate_denominators(tmp_path, monkeypatch):
    # Ephemeral validation fixture deliberately separate from the unjudged human-review corpus.
    pairs = [{"query_id": "q", "pair_id": "p"}]
    sha = "b" * 64
    monkeypatch.setattr(
        review,
        "build",
        lambda: ({"corpus_digest": sha, "pairs": pairs}, {"q": {name: ["p"] for name in PROFILES}}),
    )

    def submit(name, decision):
        path = tmp_path / name
        row = dict(
            pair_id="p",
            food="relevant",
            nutrition="relevant",
            context=decision,
            overall="relevant",
            rationale="Automated schema fixture.",
        )
        path.write_text(json.dumps(dict(reviewer=name, corpus_digest=sha, judgments=[row])))
        return path

    first, second = submit("first", "relevant"), submit("second", "insufficient")
    assert review.compare(first, second, None)["profile_metrics"] is None
    with pytest.raises(ValueError, match="independent"):
        review.compare(first, first, None)
    with pytest.raises(ValueError, match="Distinct"):
        review.compare(first, second, first)
    resolved = review.compare(first, second, submit("third", "insufficient"))["profile_metrics"]
    assert resolved["context"]["complete_queries"] == 0
    assert resolved["food"]["complete_queries"] == 1
    bad = json.loads(first.read_text())
    bad["judgments"] *= 2
    first.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="once"):
        review.compare(first, second, None)
