import json
from zipfile import ZipFile

import pytest
from memory_robustness import projection_integrity, scale, withdrawn
from review_packets import kappa, prepare_packets


def test_projection_reconciliation_for_duplicates_corrections_and_conflicts():
    result = projection_integrity()
    assert result == {
        "baseline_eligible": 10,
        "duplicate_input_same_membership": True,
        "stale_anchor_hidden": True,
        "rebuild_includes_corrected_only": True,
        "conflict_suppresses_episode": True,
        "stale_projection_remaining": 9,
    }
    assert scale(16)["duplicate_returned"] == 0


def test_no_typed_context_after_source_withdrawal():
    checks = withdrawn(5)
    assert len(checks) == 6 and any(c.pool for c in checks)
    assert all(v is None for c in checks for v in c.query.context)


def test_blinding_and_per_reviewer_sheets(tmp_path):
    packets = prepare_packets(tmp_path)
    orders = []
    for packet in packets:
        with ZipFile(tmp_path / packet["file"]) as z:
            assert set(z.namelist()) == {
                "cards.json",
                "responses.json",
                "instructions.md",
                "response-schema.json",
            }
            sheet = json.loads(z.read("responses.json"))
            assert sheet["reviewer"] == "" and all(
                row["overall"] is None for row in sheet["judgments"]
            )
            orders.append([row["pair_id"] for row in sheet["judgments"]])
    assert orders[0] != orders[1] and sorted(orders[0]) == sorted(orders[1])


def test_agreement_math_on_artificial_count_tables():
    assert kappa({"relevant/relevant": 1, "unrelated/unrelated": 1}) == 1
    assert kappa({"relevant/unrelated": 1, "unrelated/relevant": 1}) == -1
    assert kappa({"insufficient/insufficient": 2}) is None
    with pytest.raises(ValueError):
        kappa({})
