"""Exercise Archit's synthetic preprocessing on real committed canonical readings."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from t1d_api.data.schemas import CGMInput
from t1d_api.metabolic_inputs import capture_metabolic_inputs
from t1d_api.research_readiness import assess_readiness
from t1d_api.synthetic_forecast.canonical import canonical_forecast_features
from t1d_api.synthetic_forecast.contracts import HORIZONS, ForecastRequest, Reading
from t1d_api.synthetic_forecast.engine import Abstain, load_bundle, predict, snapshot
from t1d_api.synthetic_forecast.input_manifest import (
    ForecastInputManifest,
    prepare_manifest,
    reproduce_forecast,
)

from .conftest import Case

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("complete", None),
        ("irregular", "IRREGULAR_CGM_GRID"),
        ("insufficient", "INSUFFICIENT_CGM_HISTORY"),
        ("missing", "CGM_QUALITY_UNRESOLVED"),
    ],
)
def test_canonical_forecast_features(case: Case, mode: str, expected: str | None) -> None:
    latest = datetime.now(UTC) - timedelta(seconds=10)
    rows: list[CGMInput] = []
    for index in range(1 if mode == "insufficient" else 0, 12):
        measured = latest - timedelta(minutes=(11 - index) * 5)
        if mode == "irregular" and index == 5:
            measured += timedelta(seconds=1)
        missing = mode == "missing" and index == 5
        unit = "mmol/L" if index % 2 else "mg/dL"
        value = Decimal(100 + index * 5)
        if unit == "mmol/L":
            value *= Decimal("0.0555")
        rows.append(
            CGMInput.model_validate(
                {
                    "source_event_ref": f"canonical-forecast-{index}",
                    "event_time": measured,
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": measured,
                    },
                    "glucose_value": None if missing else str(value),
                    "glucose_unit": unit,
                    "sensor_status": "missing" if missing else "valid",
                    "device_ref": "synthetic-device",
                }
            )
        )
    case.service.ingest(case.scope, case.principal, "cgm", rows, f"forecast-{mode}", uuid4())
    inputs = capture_metabolic_inputs(case.database, case.scope, kinds=("cgm",))
    if expected is not None:
        with pytest.raises(Abstain, match=f"^{expected}$"):
            canonical_forecast_features(inputs)
        return

    readiness = assess_readiness(inputs)
    assert readiness.state == "criteria_pending"
    assert readiness.valid_cgm_instants == 12
    assert readiness.observed_span_seconds == 55 * 60

    online = canonical_forecast_features(inputs)
    offline_rows = [
        Reading(
            id=event.id,
            event_time=row.event_time,
            available_at=event.available_at,
            value=float(100 + index * 5),
            unit="mg/dL",
            quality="warning",
            valid_sensor=True,
            quality_flags=("INGESTED_AFTER_SOURCE_RECORDING",),
        )
        for index, (event, row) in enumerate(zip(inputs.events, rows, strict=True))
    ]
    offline = snapshot(offline_rows, inputs.cutoff)
    assert online.features == pytest.approx(offline.features)
    assert online.features[:4] == pytest.approx((1, 1.55, 1.275, 0.1))
    assert [reading.event_time for reading in online.readings] == [row.event_time for row in rows]
    assert {reading.unit for reading in online.readings} == {"mg/dL", "mmol/L"}

    bundle, artifact_sha, model_id = load_bundle()
    assert artifact_sha == "bb37755674b5bf201c7013cc71328bbc92e0b26d28bccc79385d36d8ea67c800"
    assert model_id.hex == artifact_sha[:32]
    model = next(item for item in bundle.models if item.profile == "persistence-v1")
    points = predict(online, model, HORIZONS)
    assert [point.glucose_mg_dl for point in points] == pytest.approx([155] * 4)
    assert [point.target_time for point in points] == [
        inputs.cutoff + timedelta(minutes=horizon) for horizon in HORIZONS
    ]

    request = ForecastRequest(input_cutoff=inputs.cutoff)

    def prepare(query: ForecastRequest) -> ForecastInputManifest:
        return prepare_manifest(
            case.scope,
            inputs,
            query,
            retention_policy_ref="test-only-fixture",
            retention=timedelta(minutes=5),
            audit_reference=uuid4(),
        )

    manifest = prepare(request)
    restored = ForecastInputManifest.model_validate_json(manifest.model_dump_json())
    assert restored.digest() == manifest.digest()
    assert restored.canonical_inputs_sha256 == inputs.digest()
    assert restored.feature_inputs_sha256 == online.sha256
    assert tuple(reading.id for reading in restored.readings) == tuple(
        event.id for event in inputs.events
    )
    assert reproduce_forecast(restored, manifest.digest()) == points
    tampered = restored.model_copy(update={"artifact_sha256": "0" * 64})
    with pytest.raises(Abstain, match="FORECAST_MANIFEST_INTEGRITY_FAILURE"):
        reproduce_forecast(tampered, manifest.digest())
    with pytest.raises(Abstain, match="FORECAST_ARTIFACT_MISMATCH"):
        reproduce_forecast(tampered, tampered.digest())
    with pytest.raises(Abstain, match="UNVERIFIED_HISTORICAL_VISIBILITY"):
        prepare(ForecastRequest(input_cutoff=inputs.cutoff - timedelta(seconds=1)))
