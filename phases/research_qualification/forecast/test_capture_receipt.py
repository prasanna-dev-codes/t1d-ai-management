from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from capture_receipt import Receipt, effective_leads
from t1d_api.db.session import Scope
from t1d_api.metabolic_inputs import MetabolicInputs
from t1d_api.synthetic_forecast.contracts import ForecastRequest
from t1d_api.synthetic_forecast.input_manifest import prepare_manifest, reproduce_forecast
from t1d_api.synthetic_forecast.persistence import (
    ForecastEvidenceExport,
    ForecastSource,
    StoredForecast,
)
from t1d_memory.contracts import Event
from t1d_memory.episodes import canonical_hash


def test_receipt_uses_actual_delivery_and_preserves_export_membership():
    cutoff = datetime(2025, 1, 1, tzinfo=UTC)
    scope = Scope(*(UUID(int=i) for i in [61, 62, 63]))
    events = []
    for idx in range(12):
        at = cutoff - timedelta(minutes=5 * (11 - idx), seconds=30)
        events.append(
            Event(
                id=UUID(int=idx + 1),
                study_id=scope.study_id,
                patient_id=scope.patient_id,
                kind="cgm",
                event_time=at,
                available_at=at,
                revision=1,
                source_chain=f"test:{idx}",
                quality="accepted",
                data={
                    "glucose_unit": "mg/dL",
                    "sensor_status": "valid",
                    "quality_flags": (),
                    "glucose_value": Decimal("100"),
                },
            )
        )
    m = prepare_manifest(
        scope,
        MetabolicInputs(cutoff, tuple(events)),
        ForecastRequest(input_cutoff=cutoff),
        retention_policy_ref="fixture",
        retention=timedelta(hours=24),
        audit_reference=UUID(int=99),
    )
    stored = StoredForecast(
        inputs=m,
        sources=tuple(
            ForecastSource(
                revision_id=e.id,
                study_id=e.study_id,
                patient_id=e.patient_id,
                source_ref="fixture",
                source_version="v1",
            )
            for e in events
        ),
    )
    export = ForecastEvidenceExport(
        forecast=stored,
        stored_manifest_sha256=stored.digest(),
        capture_audit_id=UUID(int=71),
        export_audit_id=UUID(int=72),
        issued_at=cutoff + timedelta(seconds=1),
        points=tuple(reproduce_forecast(m, m.digest())),
    )
    receipt = Receipt(
        scope.study_id,
        scope.patient_id,
        cutoff,
        cutoff + timedelta(minutes=2),
        canonical_hash(export.model_dump(mode="json")),
    )
    assert effective_leads(export, receipt, receipt.received) == {30: 28, 60: 58, 90: 88, 120: 118}
    with pytest.raises(ValueError, match="scope"):
        effective_leads(export, replace(receipt, patient=UUID(int=100)), receipt.received)
    with pytest.raises(ValueError, match="valid window"):
        effective_leads(export, receipt, m.expires_at)
    with pytest.raises(ValueError, match="independent receipt"):
        effective_leads(export.model_copy(update={"points": ()}), receipt, receipt.received)
    dropped = export.model_copy(update={"points": ()})
    with pytest.raises(ValueError, match="pinned artifact"):
        effective_leads(
            dropped,
            replace(receipt, export_sha256=canonical_hash(dropped.model_dump(mode="json"))),
            receipt.received,
        )
