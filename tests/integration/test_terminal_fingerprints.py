"""The terminal recovery verifier requires exact membership and fingerprints."""

import pytest

from .terminal_recovery import TABLES, verify_fingerprints


@pytest.mark.parametrize("mutation", ["missing", "changed", "duplicated"])
def test_terminal_restore_rejects_incomplete_or_altered_evidence(mutation: str) -> None:
    captured = dict.fromkeys(TABLES, "1:" + "a" * 64)
    reproduced = captured.copy()
    verify_fingerprints(captured, reproduced)
    if mutation == "missing":
        del reproduced["audit_events"]
    elif mutation == "changed":
        reproduced["personalization_journal"] = "1:" + "b" * 64
    else:
        reproduced["synthetic_forecast_receipts"] = "2:" + "a" * 64
    with pytest.raises(ValueError, match="missing or differs"):
        verify_fingerprints(captured, reproduced)
