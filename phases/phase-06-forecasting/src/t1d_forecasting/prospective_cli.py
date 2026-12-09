"""Evaluate an isolated Phase 06 shadow export and write aggregate evidence."""

import argparse
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from pydantic import ValidationError

from t1d_forecasting.contracts import ForecastContract
from t1d_forecasting.prospective import AttemptLog, Observations, Protocol, ReceiptLog, evaluate

MAX_FILE_BYTES = 128 * 1024 * 1024


def load[Model: ForecastContract](
    model: type[Model], path: Path, expected_digest: str | None = None
) -> tuple[Model, str]:
    with path.open("rb") as source:
        content = source.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("Evidence file exceeds input limit")
    digest = sha256(content).hexdigest()
    if expected_digest is not None and digest != expected_digest:
        raise ValueError("Input digest differs from independent record")
    return model.model_validate_json(content), digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("protocol", "forecasts", "receipts", "observations", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--protocol-sha256", required=True)
    parser.add_argument("--receipts-sha256", required=True)
    options = parser.parse_args()
    try:
        protocol, protocol_digest = load(Protocol, options.protocol, options.protocol_sha256)
        if protocol.evidence_kind == "prospective-shadow" and protocol.review_at > datetime.now(
            UTC
        ):
            raise ValueError("Scheduled review time has not arrived")
        log, forecasts_digest = load(AttemptLog, options.forecasts)
        journal, receipts_digest = load(ReceiptLog, options.receipts, options.receipts_sha256)
        observed, observations_digest = load(Observations, options.observations)
        result = evaluate(protocol, protocol_digest, log, journal, observed)
        result["evidence_digests"] = {
            "forecasts": forecasts_digest,
            "receipt_log": receipts_digest,
            "observations": observations_digest,
        }
        report = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
        with options.output.open("x", encoding="utf-8") as destination:
            destination.write(report + "\n")
    except ValidationError:
        parser.exit(2, "Evidence rejected because input schema validation failed.\n")
    except (ValueError, OverflowError) as error:
        parser.exit(2, f"Evidence rejected. {error}\n")
    except OSError:
        parser.exit(2, "Evidence could not be read or the report path could not be created.\n")
    return 0 if result["aggregate_engineering_gates_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
