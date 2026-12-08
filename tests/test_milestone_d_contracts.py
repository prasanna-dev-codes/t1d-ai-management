import pytest
from pydantic import ValidationError
from t1d_api.data.errors import DataError
from t1d_api.milestone_d.contracts import ContextInput, DeliveryInput, ImportInput, ProfileInput
from t1d_api.milestone_d.imports import parse_csv

NOW = "2020-01-01T12:00:00Z"
PRODUCT = "10000000-0000-4000-8000-000000000001"


def test_equivalent_clock_offsets_with_conflicting_values_require_review() -> None:
    body = ImportInput(
        device="synthetic-device",
        csv="measured_at,recorded_at,value,unit\n"
        "2020-01-01T12:00:00Z,2020-01-01T12:01:00Z,105,mg/dL\n"
        "2020-01-01T07:00:00-05:00,2020-01-01T07:01:00-05:00,106,mg/dL\n",
    )
    actual = parse_csv(body)
    assert [row.status for row, _ in actual] == ["conflict", "conflict"]
    assert all(item is None for _, item in actual)


def test_invalid_csv_schema_cannot_create_candidates() -> None:
    with pytest.raises(DataError, match="INVALID_INPUT"):
        parse_csv(ImportInput(device="test", csv="wrong,header\n1,2\n"))


def test_delivery_unknown_is_explicit_and_rates_require_basal() -> None:
    valid = {
        "identity": "fixture",
        "event_kind": "reported_actual",
        "product_revision": PRODUCT,
        "event_time": NOW,
        "source": "synthetic:report",
        "missing_reason": "unknown",
    }
    assert DeliveryInput.model_validate(valid).quantity is None
    with pytest.raises(ValidationError):
        DeliveryInput.model_validate(
            valid | {"quantity": "1", "unit": "U/hour", "missing_reason": None}
        )


def test_partial_sleep_and_pending_profile_preserve_unknowns() -> None:
    sleep = ContextInput.model_validate(
        {
            "identity": "night",
            "context_kind": "sleep",
            "started_at": NOW,
            "completion": "partial",
            "source": "synthetic:report",
        }
    )
    assert sleep.ended_at is None
    with pytest.raises(ValidationError):
        ContextInput.model_validate(sleep.model_dump() | {"completion": "complete"})
    with pytest.raises(ValidationError):
        ProfileInput.model_validate(
            {
                "identity": "profile",
                "status": "approved",
                "effective_from": NOW,
                "evidence": "synthetic:test",
                "settings": [],
            }
        )
