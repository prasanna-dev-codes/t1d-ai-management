"""Explicitly injected engineering candidate. The V1 loader never accepts this bundle."""

import hashlib
import json
import re
import threading
import time
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

import numpy as np
import onnx
from google.protobuf.message import DecodeError
from pydantic import AwareDatetime, Field, model_validator

from t1d_vision.artifacts import child_path, validate_fixed_graph
from t1d_vision.contracts import Contract, ImageQuality, Label, Probability, Version, VisionFault
from t1d_vision.images import SQUARE_PREPROCESSING_VERSION, decode, square_tensor
from t1d_vision.metrics import probabilities
from t1d_vision.runtime import ProcessBudget

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
FoodID = Annotated[str, Field(pattern=r"^food\.[a-z][a-z0-9_]*$", max_length=128)]
Reason = Literal["MAPPING_REVIEW_REQUIRED", "UNMAPPED_CLASS", "AMBIGUOUS_CLASS", "LOW_CONFIDENCE"]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class MappingRow(Contract):
    index: int = Field(ge=0, lt=80)
    label: Label
    proposed_canonical_id: FoodID | None
    mapping_status: Literal["proposed", "ambiguous", "unmapped"]
    mapping_confidence: Literal["exact_taxonomy_text", "ambiguous", "no_match"]
    aliases: list[Label]
    ambiguity: str
    ingredient_sensitive: bool
    review_status: Literal["pending"] = "pending"

    @model_validator(mode="after")
    def proposal_matches_status(self) -> "MappingRow":
        if (self.mapping_status == "proposed") != (self.proposed_canonical_id is not None):
            raise ValueError("Mapping proposal must match status")
        return self


class CandidateManifest(Contract):
    schema_id: Literal["t1d-vision-candidate-1"]
    purpose: Literal["isolated_engineering_candidate"]
    model_id: UUID
    version: Version
    preprocessing: Literal["rgb-square224-eval-v1"]
    checkpoint_sha256: Digest
    dynamic_reference_sha256: Digest
    onnx_sha256: Digest
    mapping_sha256: Digest
    parity_sha256: Digest
    evaluation_sha256: Digest
    threshold: float = 0.60
    calibration_version: Literal["phase03-val-b-temperature-v1"] | None = None
    temperature: float | None = None

    @model_validator(mode="after")
    def calibration_identity(self) -> "CandidateManifest":
        if self.threshold != 0.60 or self.temperature not in (None, 1.0130191192173763):
            raise ValueError("Unsupported candidate research settings")
        if (self.temperature is None) != (self.calibration_version is None):
            raise ValueError("Incomplete calibration identity")
        return self


class CandidateModel(Contract):
    model_id: UUID
    version: Version
    preprocessing: Literal["rgb-square224-eval-v1"]
    artifact_sha256: Digest
    calibration_version: Literal["phase03-val-b-temperature-v1"] | None


class CandidateStatus(Contract):
    experimental: Literal[True] = True
    available: bool
    model: CandidateModel | None = None


class CandidatePrediction(Contract):
    output_index: int = Field(ge=0, lt=80)
    label: Label
    raw_confidence: Probability
    calibrated_confidence: Probability | None = None
    proposed_canonical_id: FoodID | None
    mapping_status: Literal["proposed", "ambiguous", "unmapped"]


class CandidateResult(Contract):
    prediction_id: UUID
    model: CandidateModel
    image_quality: ImageQuality
    candidates: list[CandidatePrediction] = Field(min_length=3, max_length=3)
    experimental: Literal[True] = True
    status: Literal["abstained"] = "abstained"
    review_required: Literal[True] = True
    manual_selection_required: Literal[True] = True
    reason_codes: list[Reason] = Field(min_length=1, max_length=2)
    processing_ms: float = Field(ge=0)
    completed_at: AwareDatetime


def _file(root: Path, name: str, expected: str, maximum: int = 1024**2) -> bytes:
    data = child_path(root, name, maximum).read_bytes()
    if digest(data) != expected:
        raise ValueError("Candidate checksum mismatch")
    return data


def load_candidate(root: Path, pin: str) -> tuple[CandidateManifest, list[MappingRow], bytes]:
    try:
        m = CandidateManifest.model_validate_json(_file(root, "candidate.json", pin))
        if m.preprocessing != SQUARE_PREPROCESSING_VERSION:
            raise ValueError("Incompatible preprocessing")
        rows = [
            MappingRow.model_validate(r)
            for r in json.loads(_file(root, "mapping.json", m.mapping_sha256))
        ]
        if len(rows) != 80 or [r.index for r in rows] != list(range(80)):
            raise ValueError("Class order incompatible")
        if len({r.label for r in rows}) != 80:
            raise ValueError("Class labels must be unique")
        _file(root, "evaluation.json", m.evaluation_sha256)
        parity = json.loads(_file(root, "parity.json", m.parity_sha256))
        if parity.get("passed") is not True:
            raise ValueError("Candidate parity not qualified")
        graph = _file(root, "candidate.onnx", m.onnx_sha256, 100 * 1024**2)
        model = onnx.load_model_from_string(graph)
        validate_fixed_graph(model, 80)
        if (
            model.graph.input[0].name != "image"
            or model.graph.output[0].name != "logits"
            or [(x.domain, x.version) for x in model.opset_import] != [("", 17)]
        ):
            raise ValueError("Unexpected candidate graph contract")
        return m, rows, graph
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        DecodeError,
        onnx.checker.ValidationError,
    ):
        raise VisionFault(503, "MODEL_UNAVAILABLE") from None


def rank_candidate(
    values: np.ndarray[Any, Any],
    rows: list[MappingRow],
    manifest: CandidateManifest,
) -> tuple[list[CandidatePrediction], list[Reason]]:
    if values.shape != (1, 80) or not np.isfinite(values).all():
        raise VisionFault(503, "MODEL_OUTPUT_INVALID")
    raw = probabilities(values, 1.0)[0]
    calibrated = probabilities(values, manifest.temperature)[0] if manifest.temperature else None
    scores = calibrated if calibrated is not None else raw
    order = np.argsort(-values[0], kind="stable")[:3]
    top = rows[int(order[0])].mapping_status
    reasons: list[Reason] = [
        "MAPPING_REVIEW_REQUIRED"
        if top == "proposed"
        else "AMBIGUOUS_CLASS"
        if top == "ambiguous"
        else "UNMAPPED_CLASS"
    ]
    if float(scores[order[0]]) < manifest.threshold:
        reasons.append("LOW_CONFIDENCE")
    return [
        CandidatePrediction(
            output_index=int(i),
            label=rows[int(i)].label,
            raw_confidence=float(raw[i]),
            calibrated_confidence=float(calibrated[i]) if calibrated is not None else None,
            proposed_canonical_id=rows[int(i)].proposed_canonical_id,
            mapping_status=rows[int(i)].mapping_status,
        )
        for i in order
    ], reasons


def process_candidate(
    data: bytes, mime: str, root: str, operation: str, *, pin: str
) -> dict[str, Any]:
    started = time.monotonic()
    m, rows, graph = load_candidate(Path(root), pin)
    info = CandidateModel(
        model_id=m.model_id,
        version=m.version,
        preprocessing=m.preprocessing,
        artifact_sha256=m.onnx_sha256,
        calibration_version=m.calibration_version,
    )
    if operation == "status":
        return CandidateStatus(available=True, model=info).model_dump(mode="json")
    if operation != "single_label_classification":
        raise VisionFault(422, "UNSUPPORTED_CAPABILITY")
    decoded = decode(data, mime, evaluation_rgb=True)
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(graph, sess_options=options, providers=["CPUExecutionProvider"])
    values = np.asarray(session.run(["logits"], {"image": square_tensor(decoded.rgb)})[0])
    alternatives, reasons = rank_candidate(values, rows, m)
    return CandidateResult(
        prediction_id=uuid4(),
        model=info,
        image_quality=decoded.quality,
        candidates=alternatives,
        reason_codes=reasons,
        completed_at=datetime.now(UTC),
        processing_ms=(time.monotonic() - started) * 1000,
    ).model_dump(mode="json")


class CandidateRuntime:
    """Explicit programmatic opt-in; there is no default or environment configuration."""

    def __init__(self, root: Path, manifest_sha256: str) -> None:
        if not root.is_absolute() or not re.fullmatch("[0-9a-f]{64}", manifest_sha256):
            raise ValueError("Candidate needs an absolute root and a manifest pin")
        self.root = root
        self.budget = ProcessBudget(processor=partial(process_candidate, pin=manifest_sha256))

    def status(self) -> CandidateStatus:
        try:
            return CandidateStatus.model_validate(
                self.budget.run(b"", "", str(self.root), "status")
            )
        except (VisionFault, ValueError):
            return CandidateStatus(available=False)

    def analyze(
        self, data: bytes, mime: str, task: str, cancel: threading.Event | None = None
    ) -> CandidateResult:
        try:
            return CandidateResult.model_validate(
                self.budget.run(data, mime, str(self.root), task, cancel)
            )
        except ValueError:
            raise VisionFault(503, "MODEL_OUTPUT_INVALID") from None
