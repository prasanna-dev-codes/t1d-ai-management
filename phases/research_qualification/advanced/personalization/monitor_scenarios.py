"""Exercise the offline monitor on authored loss series without writing a journal."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from personalization_monitor import monitor

FIXTURE = json.loads(Path(__file__).with_name("monitoring-fixtures.json").read_bytes())


def run(scenario):
    loss = [val for count, val in scenario["segments"] for _ in range(count)]
    rows = []
    for i in range(len(loss)):
        cutoff = datetime(2020, 1, 1, tzinfo=UTC) + timedelta(hours=FIXTURE["spacing_hours"] * i)
        if i == len(loss) - 1:
            cutoff += timedelta(days=scenario.get("gap_before_final_days", 0))
        end = cutoff + timedelta(minutes=120)
        mode = scenario["feedback"]
        available = end if mode == "recorded" or (mode == "every_third" and i % 3 == 0) else None
        rows.append(
            SimpleNamespace(
                scope="fictional",
                cutoff=cutoff,
                label_end=end,
                label_available_at=available,
                partition="observation",
            )
        )
    gates, sizes, _ = monitor(rows, np.broadcast_to(np.array(loss)[:, None], (len(rows), 4)))
    active = gates[:, -1]
    rollbacks = np.flatnonzero(active[:-1] & ~active[1:]) + 1
    changes = np.flatnonzero(np.asarray(loss) > 0)
    delay = None
    if len(rollbacks) and len(changes) and rollbacks[0] >= changes[0]:
        delay = (rows[rollbacks[0]].cutoff - rows[changes[0]].cutoff).total_seconds() / 3600
    return {
        "origins": len(rows),
        "insufficient_support_origins": int((sizes < 12).sum()),
        "half_permitted_with_insufficient_support": int(gates[sizes < 12].sum()),
        "half_permitted_origins": int(active.sum()),
        "fallback_transitions": len(rollbacks),
        "final": "half" if active[-1] else "population",
        "hours_from_first_worse_origin_to_fallback": delay,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump({s["name"]: run(s) for s in FIXTURE["scenarios"]}, stream, indent=2)
        stream.write("\n")
