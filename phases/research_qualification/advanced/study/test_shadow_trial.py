from pathlib import Path

import pytest
from shadow_trial import generate, review


@pytest.mark.parametrize("cadence", [5, 15])
def test_sealed_study_and_withdrawal(tmp_path: Path, cadence: int) -> None:
    directory = tmp_path / "fictional"
    pin = generate(directory, cadence, True, True)
    result = review(directory, pin)
    assert (
        result["scheduled"],
        result["withdrawn_opportunities"],
        result["missing_nonwithdrawn_attempts"],
    ) == (24, 4, 1)
    assert not result["review"]["clinical_use_authorized"]
    assert not result["review"]["aggregate_engineering_gates_met"]
    with pytest.raises(FileExistsError):
        generate(directory, cadence, False, False)
    directory.joinpath("receipts.json").write_text("{}")
    with pytest.raises(ValueError, match="Evidence digest"):
        review(directory, pin)


def test_undisrupted_capture_and_required_independent_pin(tmp_path: Path) -> None:
    directory = tmp_path / "fictional"
    pin = generate(directory, 5, False, False)
    assert review(directory, pin)["missing_nonwithdrawn_attempts"] == 0
    with pytest.raises(ValueError, match="custody"):
        review(directory, "0" * 64)
