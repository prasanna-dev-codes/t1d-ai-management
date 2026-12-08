"""Scoped append-only storage using the existing grant and audit boundary."""

import json
from collections.abc import Mapping
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from t1d_api.auth import Principal
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.data.service import audit, digest
from t1d_api.db.session import Scope, authorize

from .contracts import StoredRevision

Table = Literal["patient_extensions", "food_references"]
_FIELDS = "id,kind,identity,revision,supersedes_id,actor_id,recorded_at,payload"


def check_scope(session: Session, scope: Scope, principal: Principal, *, write: bool) -> None:
    if write and not principal.roles.intersection({Role.RESEARCHER, Role.CLINICIAN}):
        raise DataError(404, "RESOURCE_UNAVAILABLE")
    authorize(session, scope, write)
    if (
        session.execute(
            text("SELECT synthetic FROM research_studies WHERE id=:study"),
            {"study": scope.study_id},
        ).scalar_one_or_none()
        is not True
    ):
        raise DataError(404, "RESOURCE_UNAVAILABLE")


def scope_parameters(scope: Scope) -> dict[str, UUID]:
    return {"study": scope.study_id, "patient": scope.patient_id, "actor": scope.actor_id}


def get(session: Session, table: Table, scope: Scope, identity: UUID, kind: str) -> StoredRevision:
    row = (
        session.execute(
            text(
                f"SELECT {_FIELDS} FROM {table} WHERE study_id=:study AND patient_id=:patient "
                "AND id=:id AND kind=:kind"
            ),
            {**scope_parameters(scope), "id": identity, "kind": kind},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DataError(404, "RESOURCE_UNAVAILABLE")
    return StoredRevision.model_validate(dict(row))


def list_rows(
    session: Session,
    table: Table,
    scope: Scope,
    kind: str,
) -> list[StoredRevision]:
    return [
        StoredRevision.model_validate(dict(row))
        for row in session.execute(
            text(
                f"SELECT {_FIELDS} FROM {table} WHERE study_id=:study AND patient_id=:patient "
                "AND kind=:kind ORDER BY recorded_at DESC,id DESC LIMIT 201"
            ),
            {**scope_parameters(scope), "kind": kind},
        ).mappings()
    ]


def latest(
    session: Session,
    table: Table,
    scope: Scope,
    kind: str,
    identity: str,
) -> StoredRevision | None:
    row = (
        session.execute(
            text(
                f"SELECT {_FIELDS} FROM {table} WHERE study_id=:study AND patient_id=:patient "
                "AND kind=:kind AND identity=:identity ORDER BY revision DESC LIMIT 1"
            ),
            {**scope_parameters(scope), "kind": kind, "identity": identity},
        )
        .mappings()
        .first()
    )
    return StoredRevision.model_validate(dict(row)) if row else None


def current(
    session: Session, table: Table, scope: Scope, identity: UUID, kind: str
) -> StoredRevision:
    row = get(session, table, scope, identity, kind)
    head = latest(session, table, scope, kind, row.identity)
    if head is None or head.id != identity:
        raise DataError(409, "EVENT_CONFLICT")
    return row


def append(
    session: Session,
    table: Table,
    scope: Scope,
    *,
    kind: str,
    identity: str,
    key: str,
    correlation: UUID,
    payload: Mapping[str, Any],
    predecessor: UUID | None = None,
) -> StoredRevision:
    if not key.isascii() or not key.isprintable():
        raise DataError(422, "INVALID_INPUT")
    params: dict[str, Any] = {
        **scope_parameters(scope),
        "kind": kind,
        "identity": identity,
        "key": sha256(key.encode()).hexdigest(),
        "request": digest([identity, predecessor, payload]),
    }
    for lock in (f"key:{params['key']}", f"identity:{identity}"):
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock,0))"),
            {"lock": f"{table}:{scope.study_id}:{scope.patient_id}:{kind}:{lock}"},
        )
    prior = (
        session.execute(
            text(
                f"SELECT {_FIELDS},request_sha256 FROM {table} WHERE study_id=:study "
                "AND patient_id=:patient AND actor_id=:actor AND kind=:kind AND key_sha256=:key"
            ),
            params,
        )
        .mappings()
        .first()
    )
    if prior is not None:
        if prior["request_sha256"] != params["request"]:
            raise DataError(409, "IDEMPOTENCY_CONFLICT")
        audit(session, scope, "idempotent_replay", kind, prior["id"], correlation)
        return StoredRevision.model_validate(
            {k: v for k, v in prior.items() if k != "request_sha256"}
        )
    head = latest(session, table, scope, kind, identity)
    if (head.id if head else None) != predecessor:
        raise DataError(409, "EVENT_CONFLICT")
    params.update(
        id=uuid4(),
        predecessor=predecessor,
        revision=head.revision + 1 if head else 1,
        payload=json.dumps(dict(payload), allow_nan=False),
    )
    item = (
        session.execute(
            text(
                f"INSERT INTO {table} (id,study_id,patient_id,actor_id,kind,identity,revision,"
                "supersedes_id,payload,request_sha256,key_sha256) "
                "VALUES (:id,:study,:patient,:actor,"
                ":kind,:identity,:revision,:predecessor,CAST(:payload AS jsonb),:request,:key) "
                f"RETURNING {_FIELDS}"
            ),
            params,
        )
        .mappings()
        .one()
    )
    audit(session, scope, "milestone_d_append", kind, item["id"], correlation, item["revision"])
    return StoredRevision.model_validate(dict(item))
