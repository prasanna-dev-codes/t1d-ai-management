"""Read exact Milestone D evidence from the existing scoped PostgreSQL stores."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session
from t1d_memory.contracts import DEFINITION, RetrievalResult

from t1d_api.data.errors import DataError
from t1d_api.db.session import Scope
from t1d_api.memory_extension_evidence import (
    ExtensionReference,
    ExtensionRevision,
    SourceVersion,
    resolve_extension,
    select_historical_extensions,
)
from t1d_api.milestone_d.contracts import StoredRevision

MAX_EXTENSION_REVISIONS = 5000
Membership = dict[UUID, tuple[UUID, ...]]


def read_extensions(
    session: Session,
    scope: Scope,
    cutoff: datetime,
    *,
    ids: tuple[UUID, ...] | None = None,
    fresh: bool = False,
) -> tuple[list[ExtensionRevision], set[SourceVersion], set[UUID]]:
    params = {"study": scope.study_id, "patient": scope.patient_id, "cutoff": cutoff}
    fields = "id,kind,identity,revision,supersedes_id,actor_id,recorded_at,payload"
    scoped = (
        "FROM patient_extensions WHERE study_id=:study AND patient_id=:patient "
        "AND kind IN ('delivery','context') AND recorded_at<=:cutoff"
    )
    if ids is None:
        selected = (
            f"SELECT DISTINCT ON (kind,identity) {fields} {scoped} "
            "ORDER BY kind,identity,revision DESC LIMIT :limit"
        )
    else:
        selected = f"SELECT {fields} {scoped} AND id=ANY(CAST(:ids AS uuid[]))"
    rows = session.execute(
        text(
            f"WITH selected AS ({selected}) "
            "SELECT evidence.*, source.source_ref, source.source_version, product.id AS product_id "
            "FROM selected evidence "
            "LEFT JOIN data_sources source ON source.study_id=:study AND source.approved "
            "AND source.source_type='synthetic' AND source.source_ref=evidence.payload->>'source' "
            "AND source.source_version=evidence.payload->>'source_version' "
            "LEFT JOIN patient_extensions product ON product.study_id=:study "
            "AND product.patient_id=:patient AND product.kind='product' "
            "AND product.id::text=evidence.payload->>'product_revision' "
            "AND product.recorded_at<=:cutoff AND product.payload->>'review'='approved' "
            "AND NOT EXISTS (SELECT 1 FROM patient_extensions withdrawn "
            "WHERE withdrawn.study_id=product.study_id AND withdrawn.patient_id=product.patient_id "
            "AND withdrawn.kind='product' AND withdrawn.identity=product.identity "
            "AND withdrawn.revision>product.revision AND withdrawn.payload->>'review'='withdrawn') "
            "WHERE NOT :fresh OR NOT EXISTS (SELECT 1 FROM patient_extensions successor "
            "WHERE successor.study_id=:study AND successor.patient_id=:patient "
            "AND successor.supersedes_id=evidence.id)"
        ),
        {**params, "limit": MAX_EXTENSION_REVISIONS + 1, "ids": list(ids or ()), "fresh": fresh},
    ).mappings()
    revisions: list[ExtensionRevision] = []
    sources: set[SourceVersion] = set()
    products: set[UUID] = set()
    for raw in rows:
        if len(revisions) == MAX_EXTENSION_REVISIONS:
            raise DataError(503, "MEMORY_HISTORY_LIMIT")
        row = dict(raw)
        ref = row.pop("source_ref")
        version = row.pop("source_version")
        product = row.pop("product_id")
        source = (ref, version) if ref is not None and version is not None else None
        if source is not None:
            sources.add(source)
        if product is not None:
            products.add(product)
        revisions.append(
            ExtensionRevision(
                scope.study_id,
                scope.patient_id,
                StoredRevision.model_validate(row),
                source,
                # The synthetic write route validates the typed evidence and the exact source
                # version. Legacy rows without a registered binding carry no quality assertion.
                "accepted" if source is not None else None,
            )
        )
    return revisions, sources, products


def extension_membership(
    result: RetrievalResult,
    scope: Scope,
    capture: tuple[list[ExtensionRevision], set[SourceVersion], set[UUID]],
) -> tuple[tuple[ExtensionReference, ...], Membership]:
    revisions, sources, products = capture
    refs: dict[UUID, ExtensionReference] = {}
    membership: Membership = {}
    for episode in result.episodes:
        available = select_historical_extensions(
            revisions,
            scope,
            window_start=episode.event_time - timedelta(minutes=DEFINITION.context_minutes),
            window_end=episode.event_time + timedelta(minutes=DEFINITION.response_minutes),
            cutoff=result.input_cutoff,
            approved_sources=sources,
            approved_products=products,
        )
        if available:
            ids = tuple(sorted(item.reference.revision_id for item in available))
            membership[episode.episode_id] = ids
            refs.update({item.reference.revision_id: item.reference for item in available})
    return tuple(sorted(refs.values(), key=lambda ref: (ref.kind, ref.revision_id))), membership


def verify_extensions(
    session: Session,
    scope: Scope,
    cutoff: datetime,
    refs: tuple[ExtensionReference, ...],
    *,
    fresh: bool,
) -> None:
    ids = tuple(ref.revision_id for ref in refs)
    rows, sources, products = read_extensions(session, scope, cutoff, ids=ids, fresh=fresh)
    found = {row.record.id: resolve_extension(row, scope, sources, products) for row in rows}
    if any(
        resolved is None or resolved.reference != ref
        for ref in refs
        for resolved in (found.get(ref.revision_id),)
    ):
        raise DataError(503, "MEMORY_SNAPSHOT_CHANGED" if fresh else "MEMORY_SNAPSHOT_UNAVAILABLE")
