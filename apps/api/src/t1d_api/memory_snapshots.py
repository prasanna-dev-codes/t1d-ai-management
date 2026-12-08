"""Protected, bounded Phase 05 retrieval manifests for exact research replay."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session
from t1d_memory.contracts import (
    Contract,
    Episode,
    ExplicitTime,
    Nutrients,
    RetrievalRequest,
    RetrievalResult,
)
from t1d_memory.episodes import canonical_hash

from t1d_api.data.errors import DataError
from t1d_api.db.session import Scope

Score = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class RankingInputs(Contract):
    query: RetrievalRequest
    foods: tuple[str, ...]
    nutrients: Nutrients
    candidates: list[Episode] = Field(max_length=1000)
    vectors: dict[str, Score] | None
    graphs: dict[str, Score] | None
    watermark: ExplicitTime | None


class MemorySnapshot(Contract):
    version: Literal["memory-snapshot-v1"] = "memory-snapshot-v1"
    id: UUID
    study_id: UUID
    patient_id: UUID
    captured_at: ExplicitTime
    expires_at: ExplicitTime
    definition_hash: str
    ranking_version: str
    embedding_version: str | None
    result_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_revision_ids: list[UUID] = Field(min_length=1, max_length=20000)
    inputs: RankingInputs

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


def result_digest(result: RetrievalResult) -> str:
    """Bind normalized ranking output while allowing a new audit reference on replay."""
    return canonical_hash(result.model_dump(mode="json", exclude={"audit_reference"}))


def save_snapshot(session: Session, scope: Scope, snapshot: MemorySnapshot) -> None:
    payload = snapshot.model_dump_json()
    if len(payload.encode("utf-8")) > 8 * 1024 * 1024:
        raise DataError(503, "MEMORY_SNAPSHOT_LIMIT")
    session.execute(
        text(
            "INSERT INTO memory_retrieval_snapshots "
            "(id,study_id,patient_id,captured_at,expires_at,digest,manifest) VALUES "
            "(:id,:study,:patient,:captured,:expires,:digest,CAST(:manifest AS jsonb))"
        ),
        {
            "id": snapshot.id,
            "study": scope.study_id,
            "patient": scope.patient_id,
            "captured": snapshot.captured_at,
            "expires": snapshot.expires_at,
            "digest": snapshot.digest(),
            "manifest": payload,
        },
    )


def load_snapshot(session: Session, scope: Scope, identity: UUID) -> MemorySnapshot:
    row = (
        session.execute(
            text(
                "SELECT captured_at,expires_at,digest,manifest FROM memory_retrieval_snapshots "
                "WHERE id=:id AND study_id=:study AND patient_id=:patient "
                "AND expires_at>clock_timestamp()"
            ),
            {"id": identity, "study": scope.study_id, "patient": scope.patient_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise DataError(404, "MEMORY_SNAPSHOT_UNAVAILABLE")
    snapshot = MemorySnapshot.model_validate(row["manifest"])
    if (
        snapshot.id != identity
        or snapshot.study_id != scope.study_id
        or snapshot.patient_id != scope.patient_id
        or snapshot.captured_at != row["captured_at"]
        or snapshot.expires_at != row["expires_at"]
        or snapshot.digest() != row["digest"]
    ):
        raise DataError(503, "MEMORY_SNAPSHOT_UNAVAILABLE")
    return snapshot


def verify_sources(session: Session, scope: Scope, ids: list[UUID], *, fresh: bool) -> None:
    """One committed read checks source approval and, for fresh results, successors."""
    result = session.execute(
        text(
            "SELECT count(*) FROM event_revisions e JOIN data_sources s ON "
            "(s.study_id,s.source_ref,s.source_version)=(e.study_id,e.source_ref,e.source_version) "
            "WHERE e.study_id=:study AND e.patient_id=:patient "
            "AND e.id=ANY(CAST(:ids AS uuid[])) AND s.approved "
            "AND (NOT :fresh OR NOT EXISTS (SELECT 1 FROM event_revisions newer "
            "WHERE newer.study_id=e.study_id AND newer.patient_id=e.patient_id "
            "AND newer.supersedes_id=e.id))"
        ),
        {"study": scope.study_id, "patient": scope.patient_id, "ids": ids, "fresh": fresh},
    ).scalar_one()
    if result != len(ids):
        raise DataError(503, "MEMORY_SNAPSHOT_CHANGED" if fresh else "MEMORY_SNAPSHOT_UNAVAILABLE")


def committed_cutoff(session: Session) -> datetime:
    """Take the first MVCC view and use the database statement clock for the cutoff."""
    cutoff, _ = session.execute(
        text("SELECT statement_timestamp(), pg_current_snapshot()::text")
    ).one()
    if not isinstance(cutoff, datetime) or cutoff.utcoffset() is None:
        raise ValueError("Expected an aware database clock")
    return cutoff
