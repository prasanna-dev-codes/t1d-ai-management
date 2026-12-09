import json
from pathlib import Path

from t1d_api.milestone_d.contracts import ImportInput
from t1d_api.milestone_d.imports import parse_csv


def test_fictional_sensor_categories_and_unknown_values():
    csv = Path(__file__).with_name("synthetic-history.csv").read_text()
    rows = parse_csv(
        ImportInput(device="fixture", format_version="synthetic-libre-csv-v1", csv=csv)
    )
    assert [r.status for r, _ in rows] == [
        "accepted",
        "accepted",
        "duplicate",
        "quarantined",
        "quarantined",
    ]
    assert rows[0][1].source_event_ref != rows[1][1].source_event_ref


def test_evidence_records_separate_market_presentations():
    evidence = json.loads(Path(__file__).with_name("india-product-evidence.json").read_text())
    ids = {d["id"] for d in evidence["documents"]}
    rows = evidence["presentations"]
    assert not evidence["approved_runtime_entries"]
    assert len({(r["brand"], r["presentation"]) for r in rows}) == len(rows)
    assert all(set(row["documents"]) <= ids and row["unresolved"] for row in rows)
