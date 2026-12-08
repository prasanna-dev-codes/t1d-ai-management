"""Candidate contract and square-resize tests that leave the V1 defaults alone."""

import io
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from t1d_api.app import create_app
from t1d_api.config import Settings
from t1d_vision.candidate import (
    CandidateManifest,
    CandidateRuntime,
    MappingRow,
    load_candidate,
    rank_candidate,
)
from t1d_vision.contracts import VisionFault
from t1d_vision.images import decode, square_tensor, tensor


def manifest() -> CandidateManifest:
    return CandidateManifest(
        schema_id="t1d-vision-candidate-1",
        purpose="isolated_engineering_candidate",
        model_id=uuid4(),
        version="test",
        preprocessing="rgb-square224-eval-v1",
        checkpoint_sha256="0" * 64,
        dynamic_reference_sha256="0" * 64,
        onnx_sha256="0" * 64,
        mapping_sha256="0" * 64,
        parity_sha256="0" * 64,
        evaluation_sha256="0" * 64,
    )


def test_candidate_route_absent_by_default() -> None:
    app = create_app(Settings(environment="test"))
    with TestClient(app) as client:
        result = client.get(f"/api/v2/patients/{uuid4()}/vision-candidate/model")
        assert result.status_code == 404
    assert all("/vision-candidate" not in path for path in app.openapi()["paths"])


def test_candidate_cannot_be_injected_into_non_test_app(tmp_path: Path) -> None:
    runtime = CandidateRuntime(tmp_path, "0" * 64)
    with pytest.raises(ValueError, match="isolated test app"):
        create_app(Settings(environment="development"), vision_candidate=runtime)


def test_square_resize_and_orientation_are_distinct_from_v1() -> None:
    image = Image.new("RGB", (64, 32), (200, 40, 5))
    exif = image.getexif()
    exif[274] = 6
    encoded = io.BytesIO()
    image.save(encoded, "JPEG", exif=exif)
    data = encoded.getvalue()
    new = decode(data, "image/jpeg", evaluation_rgb=True)
    legacy = decode(data, "image/jpeg")
    assert new.rgb.size == (64, 32)
    assert legacy.rgb.size == (32, 64)
    x = square_tensor(new.rgb)
    assert x.shape == (1, 3, 224, 224) and x.dtype == np.float32 and x.flags.c_contiguous
    pixel = np.asarray(new.rgb.getpixel((0, 0)), dtype=np.float32)
    expected = (pixel / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    np.testing.assert_allclose(x[0, :, 0, 0], expected, atol=1e-6)
    assert not np.array_equal(x, tensor(new.rgb))


def test_low_confidence_and_unmapped() -> None:
    rows = [
        MappingRow(
            index=i,
            label=f"item {i}",
            proposed_canonical_id=None,
            mapping_status="unmapped",
            mapping_confidence="no_match",
            aliases=[],
            ambiguity="review required",
            ingredient_sensitive=False,
        )
        for i in range(80)
    ]
    ranked, reasons = rank_candidate(np.zeros((1, 80)), rows, manifest())
    assert [x.output_index for x in ranked] == [0, 1, 2]
    assert ranked[0].raw_confidence == pytest.approx(1 / 80)
    assert ranked[0].calibrated_confidence is None
    assert ranked[0].proposed_canonical_id is None
    assert reasons == ["UNMAPPED_CLASS", "LOW_CONFIDENCE"]


def test_manifest_pin_and_incompatible_preprocessing(tmp_path: Path) -> None:
    import hashlib
    import json

    m = manifest().model_dump(mode="json")
    m["preprocessing"] = "rgb-letterbox224-v1"
    data = json.dumps(m).encode()
    (tmp_path / "candidate.json").write_bytes(data)
    for pin in ("0" * 64, hashlib.sha256(data).hexdigest()):
        with pytest.raises(VisionFault, match="MODEL_UNAVAILABLE"):
            load_candidate(tmp_path, pin)
