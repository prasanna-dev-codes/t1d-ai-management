"""Exercise history-only personalized inference with a deterministic frozen model."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import predict as inference
import pytest
from artifact import InferenceArtifact
from t1d_forecasting.datasets import OfflineEvent, SourceData


@pytest.mark.parametrize(
    ("offsets", "track", "supported"),
    [
        (list(range(80)), "cold", False),
        (list(range(40)) + list(range(2880, 2920)), "warm", False),
        (list(range(240)) + list(range(2880, 2920)), "warm", True),
    ],
)
def test_forecast_discloses_actual_point_changes(
    offsets: list[int], track: str, supported: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = datetime(2020, 1, 1)
    source = SourceData(
        tuple(
            OfflineEvent(
                "physiocgm",
                "fictional",
                "unsplit",
                "glucose",
                start + timedelta(minutes=5 * i),
                "synthetic",
                170.0,
                "mg/dL",
                "a" * 64,
                i,
            )
            for i in offsets
        ),
        0,
        "a" * 64,
    )
    hashes = {"model": "b" * 64}
    profiles = ["frozen-v5", "frozen-v5", "context-offset", "context-offset"]
    artifact = InferenceArtifact.model_validate(
        {
            "point_profiles": profiles,
            "frozen_profiles": ["v4"] * 4,
            "model_sha256": hashes,
            "constant_radii": [10] * 4,
            "normalized_quantile": None,
            "calibration_participants": 3,
        }
    )
    path = tmp_path / "profile.json"
    path.write_text(artifact.model_dump_json())

    def frozen(matrix: Any, *args: Any) -> tuple[Any, dict[str, Any], dict[str, str]]:
        return (
            np.full((len(matrix), 4), 150.0),
            {"selected_by_horizon": ["v4"] * 4, "calibration_radii": [10.0] * 4},
            hashes,
        )

    monkeypatch.setattr(inference, "predict_frozen", frozen)
    result = inference.predict((source,), "physiocgm", "fictional", tmp_path, tmp_path, path)
    assert result["history_track"] == track
    assert result["recent_feedback_supported"] == supported
    assert result["point_changed_from_frozen_by_horizon"] == [False, False, supported, supported]
    assert result["point_changed_from_frozen_by_horizon"] == [
        point["glucose_mg_dl"] != 150.0 for point in result["points"]
    ]
