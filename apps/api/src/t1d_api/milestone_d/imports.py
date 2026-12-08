"""Historical import for a fictional, explicitly offset-bearing CSV format."""

import csv
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import CGMInput, glucose
from t1d_api.data.service import DataService, audit, digest
from t1d_api.db.models import EventRevision
from t1d_api.db.session import Database, Scope

from .clocks import ClockProblem, parse_clock
from .contracts import ImportCommit, ImportInput, ImportPreview, ImportRow
from .store import append, check_scope, get, latest

_LEGACY_HEADER = ["measured_at", "recorded_at", "value", "unit"]
_LIBRE_HEADER = ["device", "category", "measured", "recorded", "value", "unit"]


def _evidence(raw: str) -> str:
    return raw[:64] if all(char in "0123456789TtZz:+-. " for char in raw) else ""


def parse_csv(body: ImportInput) -> list[tuple[ImportRow, CGMInput | None]]:
    libre = body.format_version == "synthetic-libre-csv-v1"
    if len(body.csv.encode()) > 64000:
        raise DataError(413, "PAYLOAD_TOO_LARGE")
    try:
        zone = ZoneInfo(body.clock_zone) if body.clock_zone else None
        reader = csv.reader(StringIO(body.csv, newline=""), strict=True)
        if next(reader, None) != (_LIBRE_HEADER if libre else _LEGACY_HEADER):
            raise DataError(422, "INVALID_INPUT")
        records = list(reader)
    except (csv.Error, ZoneInfoNotFoundError, ValueError) as exc:
        raise DataError(422, "INVALID_INPUT") from exc
    if not 1 <= len(records) <= 100:
        raise DataError(422, "INVALID_INPUT")
    rows: list[tuple[ImportRow, CGMInput | None]] = []
    seen: dict[str, CGMInput] = {}
    conflicts: set[str] = set()
    now = datetime.now(UTC)
    for ordinal, parts in enumerate(records, 1):
        clock, recorded_clock = "", None
        category: Literal["historical_sensor", "scan_sensor"] | None = None
        try:
            if libre:
                device, raw_category, raw_clock, raw_recorded, value, unit = parts
                if device != body.device:
                    raise ClockProblem("DEVICE_MISMATCH")
                if raw_category not in {"historical_sensor", "scan_sensor"}:
                    raise ClockProblem("UNSUPPORTED_CATEGORY")
                category = (
                    "historical_sensor" if raw_category == "historical_sensor" else "scan_sensor"
                )
            else:
                raw_clock, raw_recorded, value, unit = parts
            clock, recorded_clock = _evidence(raw_clock), _evidence(raw_recorded)
            if not libre and zone is None:
                measured, recorded = (
                    datetime.fromisoformat(raw_clock),
                    datetime.fromisoformat(raw_recorded),
                )
                if measured.utcoffset() is None or recorded.utcoffset() is None:
                    raise ClockProblem("EXPLICIT_OFFSET_REQUIRED")
            else:
                measured = parse_clock(raw_clock, zone)
                recorded = parse_clock(raw_recorded, zone)
            if not measured <= recorded <= now:
                raise ClockProblem("INVALID_RECORDING_TIME")
            stamp = measured.astimezone(UTC).isoformat()
            key = (
                f"{body.device}:{stamp}"
                if category is None
                else f"{body.device}:{category}:{stamp}"
            )
            item = CGMInput.model_validate(
                {
                    "source_event_ref": sha256(key.encode()).hexdigest(),
                    "event_time": measured,
                    "device_ref": body.device,
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": recorded,
                        "transformation_version": body.format_version,
                    },
                    "glucose_value": value,
                    "glucose_unit": unit,
                    "sensor_status": "valid",
                }
            )
        except (ValidationError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ClockProblem) else "INVALID_READING"
            if reason == "TIMEZONE_UNAVAILABLE" and not libre:
                reason = "EXPLICIT_OFFSET_REQUIRED"
            rows.append(
                (
                    ImportRow(
                        row=ordinal,
                        status="quarantined",
                        reason=reason,
                        original_clock=clock,
                        original_recorded_clock=recorded_clock,
                        category=category,
                    ),
                    None,
                )
            )
            continue
        assert item.glucose_value is not None
        conversion = glucose(item.glucose_value, item.glucose_unit, "mmol/L")
        row = ImportRow(
            row=ordinal,
            status="accepted",
            reason=None,
            original_clock=clock,
            original_recorded_clock=recorded_clock,
            category=category,
            normalized_mmol_l=str(conversion.value),
            normalization_version=conversion.version,
        )
        previous = seen.get(item.source_event_ref)
        if previous is not None:
            status = "duplicate" if previous == item else "conflict"
            if status == "conflict":
                conflicts.add(item.source_event_ref)
            rows.append(
                (row.model_copy(update={"status": status, "reason": "REPEATED_MEASUREMENT"}), None)
            )
        else:
            seen[item.source_event_ref] = item
            rows.append((row, item))
    # A conflicting clock within one file requires adjudication of every candidate at that clock.
    return [
        (
            row.model_copy(update={"status": "conflict", "reason": "REPEATED_MEASUREMENT"}),
            None,
        )
        if item and item.source_event_ref in conflicts
        else (row, item)
        for row, item in rows
    ]


def create_preview(
    session: Session,
    scope: Scope,
    body: ImportInput,
    key: str,
    correlation: UUID,
) -> ImportPreview:
    checksum = sha256(body.csv.encode()).hexdigest()
    identity = sha256(f"{scope.actor_id}:{key}".encode()).hexdigest()
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": f"preview:{scope.study_id}:{scope.patient_id}:{identity}"},
    )
    existing = latest(session, "patient_extensions", scope, "cgm_preview", identity)
    if existing:
        if (
            existing.actor_id != scope.actor_id
            or existing.payload["sha256"] != checksum
            or existing.payload["device"] != body.device
            or existing.payload.get("format_version", "synthetic-cgm-offset-v1")
            != body.format_version
            or existing.payload.get("clock_zone") != body.clock_zone
        ):
            raise DataError(409, "IDEMPOTENCY_CONFLICT")
        audit(session, scope, "idempotent_replay", "cgm_preview", existing.id, correlation)
        return ImportPreview.model_validate(
            {
                "id": existing.id,
                "sha256": checksum,
                "rows": existing.payload["rows"],
                "format_version": body.format_version,
            }
        )
    rows, candidates = [], {}
    for row, item in parse_csv(body):
        if item is not None:
            prior = session.scalar(
                select(EventRevision)
                .where(
                    EventRevision.study_id == scope.study_id,
                    EventRevision.patient_id == scope.patient_id,
                    EventRevision.kind == "cgm",
                    EventRevision.source_ref == "synthetic:fixture",
                    EventRevision.stream_ref == item.device_ref,
                    EventRevision.source_event_ref == item.source_event_ref,
                )
                .order_by(EventRevision.revision.desc())
                .limit(1)
            )
            if prior is not None:
                row = row.model_copy(
                    update={
                        "status": "duplicate"
                        if prior.content_digest == digest(item.model_dump())
                        else "conflict",
                        "reason": "EXISTING_MEASUREMENT",
                    }
                )
            else:
                candidates[str(row.row)] = item.model_dump(mode="json")
        rows.append(row)
    # Store reviewed row evidence and validated candidates, never the uploaded CSV.
    saved = append(
        session,
        "patient_extensions",
        scope,
        kind="cgm_preview",
        identity=identity,
        key=key,
        correlation=correlation,
        payload={
            "sha256": checksum,
            "device": body.device,
            "format_version": body.format_version,
            "clock_zone": body.clock_zone,
            "rows": [row.model_dump() for row in rows],
            "candidates": candidates,
        },
    )
    return ImportPreview.model_validate(
        {
            "id": saved.id,
            "sha256": saved.payload["sha256"],
            "rows": saved.payload["rows"],
            "format_version": body.format_version,
        }
    )


def commit_preview(
    db: Database,
    scope: Scope,
    principal: Principal,
    body: ImportCommit,
    key: str,
    correlation: UUID,
) -> dict[str, Any]:
    with db.sessions.begin() as session:
        check_scope(session, scope, principal, write=True)
        preview = get(session, "patient_extensions", scope, body.preview_id, "cgm_preview")
    if preview.actor_id != scope.actor_id:
        raise DataError(404, "RESOURCE_UNAVAILABLE")
    if preview.payload["sha256"] != body.sha256 or len(set(body.accepted_rows)) != len(
        body.accepted_rows
    ):
        raise DataError(409, "EVENT_CONFLICT")
    candidates = preview.payload["candidates"]
    if not isinstance(candidates, dict) or any(
        str(row) not in candidates for row in body.accepted_rows
    ):
        raise DataError(422, "INVALID_INPUT")
    items = [CGMInput.model_validate(candidates[str(row)]) for row in sorted(body.accepted_rows)]
    canonical_key = "import:" + sha256(f"{body.preview_id}:{key}".encode()).hexdigest()

    def record(session: Session, receipt: dict[str, Any]) -> None:
        check_scope(session, scope, principal, write=True)
        previous = latest(session, "patient_extensions", scope, "cgm_commit", str(preview.id))
        payload: dict[str, Any] = {
            "preview_id": str(preview.id),
            "sha256": body.sha256,
            "receipt": receipt,
        }
        # A V1 canonical retry already proves the selected readings match. Reuse the
        # old manifest shape for pre-reconciliation receipts without modifying them.
        if previous is None or "accepted_rows" in previous.payload:
            payload["accepted_rows"] = sorted(body.accepted_rows)
        append(
            session,
            "patient_extensions",
            scope,
            kind="cgm_commit",
            identity=str(preview.id),
            key=key,
            correlation=correlation,
            payload=payload,
        )

    return DataService(db).ingest(
        scope, principal, "cgm", items, canonical_key, correlation, on_commit=record
    )
