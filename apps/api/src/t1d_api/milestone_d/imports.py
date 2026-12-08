"""Historical import for a fictional, explicitly offset-bearing CSV format."""

import csv
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from typing import Any, Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.data.errors import DataError
from t1d_api.data.schemas import CGMInput
from t1d_api.data.service import DataService, audit, digest
from t1d_api.db.models import EventRevision
from t1d_api.db.session import Database, Scope

from .contracts import ImportCommit, ImportInput, ImportPreview, ImportRow
from .store import append, check_scope, get, latest

_HEADER = ["measured_at", "recorded_at", "value", "unit"]
_VERSION = "synthetic-cgm-offset-v1"


def parse_csv(body: ImportInput) -> list[tuple[ImportRow, CGMInput | None]]:
    try:
        reader = csv.reader(StringIO(body.csv, newline=""), strict=True)
        if next(reader, None) != _HEADER:
            raise DataError(422, "INVALID_INPUT")
        records = list(reader)
    except csv.Error as exc:
        raise DataError(422, "INVALID_INPUT") from exc
    if not 1 <= len(records) <= 100:
        raise DataError(422, "INVALID_INPUT")
    rows: list[tuple[ImportRow, CGMInput | None]] = []
    seen: dict[str, CGMInput] = {}
    conflicts: set[str] = set()
    now = datetime.now(UTC)
    for ordinal, parts in enumerate(records, 1):
        clock = parts[0][:64] if parts else ""
        # Retain only timestamp-like source evidence, not arbitrary rejected file text.
        if any(char not in "0123456789TtZz:+-. " for char in clock):
            clock = ""
        item = None
        try:
            if len(parts) != 4:
                raise ValueError()
            measured = datetime.fromisoformat(parts[0])
            recorded = datetime.fromisoformat(parts[1])
            if measured.utcoffset() is None or recorded.utcoffset() is None:
                rows.append(
                    (
                        ImportRow(
                            row=ordinal,
                            status="quarantined",
                            reason="EXPLICIT_OFFSET_REQUIRED",
                            original_clock=clock,
                        ),
                        None,
                    )
                )
                continue
            if not measured <= recorded <= now:
                raise ValueError()
            identity = sha256(
                f"{body.device}:{measured.astimezone(UTC).isoformat()}".encode()
            ).hexdigest()
            item = CGMInput.model_validate(
                {
                    "source_event_ref": identity,
                    "event_time": parts[0],
                    "provenance": {
                        "source_type": "synthetic",
                        "source_ref": "synthetic:fixture",
                        "source_version": "1",
                        "recorded_at": parts[1],
                        "transformation_version": _VERSION,
                    },
                    "glucose_value": parts[2],
                    "glucose_unit": parts[3],
                    "device_ref": body.device,
                    "sensor_status": "valid",
                }
            )
        except (ValidationError, ValueError):
            rows.append(
                (
                    ImportRow(
                        row=ordinal,
                        status="quarantined",
                        reason="INVALID_READING",
                        original_clock=clock,
                    ),
                    None,
                )
            )
            continue
        previous = seen.get(item.source_event_ref)
        if previous is not None:
            status: Literal["duplicate", "conflict"] = (
                "duplicate" if previous == item else "conflict"
            )
            if status == "conflict":
                conflicts.add(item.source_event_ref)
            rows.append(
                (
                    ImportRow(
                        row=ordinal,
                        status=status,
                        reason="REPEATED_MEASUREMENT",
                        original_clock=clock,
                    ),
                    None,
                )
            )
            continue
        seen[item.source_event_ref] = item
        rows.append(
            (ImportRow(row=ordinal, status="accepted", reason=None, original_clock=clock), item)
        )
    # A conflicting clock within one file requires adjudication of every candidate at that clock.
    return [
        (
            ImportRow(
                row=row.row,
                status="conflict",
                reason="REPEATED_MEASUREMENT",
                original_clock=row.original_clock,
            ),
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
        ):
            raise DataError(409, "IDEMPOTENCY_CONFLICT")
        audit(session, scope, "idempotent_replay", "cgm_preview", existing.id, correlation)
        return ImportPreview.model_validate(
            {
                "id": existing.id,
                "sha256": checksum,
                "rows": existing.payload["rows"],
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
            "rows": [row.model_dump() for row in rows],
            "candidates": candidates,
        },
    )
    return ImportPreview.model_validate(
        {
            "id": saved.id,
            "sha256": saved.payload["sha256"],
            "rows": saved.payload["rows"],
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
        append(
            session,
            "patient_extensions",
            scope,
            kind="cgm_commit",
            identity=str(preview.id),
            key=key,
            correlation=correlation,
            payload={"preview_id": str(preview.id), "sha256": body.sha256, "receipt": receipt},
        )

    return DataService(db).ingest(
        scope, principal, "cgm", items, canonical_key, correlation, on_commit=record
    )
