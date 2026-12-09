from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from t1d_forecasting.analogue_models import NEURAL_LAYERS, predict_frozen, read_neural
from t1d_forecasting.analogues import ANALOGUE_FEATURE_NAMES


def test_checked_neural_bytes_match_file_reader(tmp_path: Path) -> None:
    n = len(ANALOGUE_FEATURE_NAMES)
    sizes = (n, *NEURAL_LAYERS, 4)
    arrays = {"mean": np.zeros(n), "scale": np.ones(n)}
    for index, (n_in, n_out) in enumerate(zip(sizes, sizes[1:], strict=False)):
        arrays[f"weight_{index}"] = np.zeros((n_in, n_out))
        arrays[f"bias_{index}"] = np.zeros(n_out)
    path = tmp_path / "fictional.npz"
    np.savez(path, **arrays)
    verified = read_neural(BytesIO(path.read_bytes()))
    for key, value in read_neural(path).items():
        np.testing.assert_array_equal(value, verified[key])


def test_report_identity_checked_before_model_selection(tmp_path: Path) -> None:
    pytest.importorskip("xgboost")
    (tmp_path / "report.json").write_text("{}")
    with pytest.raises(ValueError, match="Unrecognized research model manifest"):
        predict_frozen(
            np.zeros((1, 97)), np.zeros((1, 1)), tmp_path, tmp_path, expected_report_sha256="f" * 64
        )
