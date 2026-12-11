"""Protected, bounded Phase 05 retrieval manifests for exact research replay."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter, model_validator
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
from t1d_api.memory_extension_evidence import ExtensionReference
from t1d_api.memory_extension_store import MAX_EXTENSION_REVISIONS, Membership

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


class MemorySnapshotV2(Contract):
    version: Literal["memory-snapshot-v2"] = "memory-snapshot-v2"
    core: MemorySnapshot
    extension_refs: Annotated[
        tuple[ExtensionReference, ...], Field(min_length=1, max_length=MAX_EXTENSION_REVISIONS)
    ]
    episode_extensions: Membership
    enriched_result_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def check_membership(self) -> "MemorySnapshotV2":
        references = {ref.revision_id for ref in self.extension_refs}
        candidates = {episode.id for episode in self.core.inputs.candidates}
        assigned = {identity for ids in self.episode_extensions.values() for identity in ids}
        if (
            len(references) != len(self.extension_refs)
            or self.extension_refs
            != tuple(sorted(self.extension_refs, key=lambda ref: (ref.kind, ref.revision_id)))
            or not candidates.issuperset(self.episode_extensions)
            or assigned != references
            or any(
                not ids or tuple(sorted(set(ids))) != ids
                for ids in self.episode_extensions.values()
            )
        ):
            raise ValueError("Invalid snapshot extension membership")
        return self

    def digest(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


StoredMemorySnapshot = Annotated[MemorySnapshot | MemorySnapshotV2, Field(discriminator="version")]
_manifest = TypeAdapter[StoredMemorySnapshot](StoredMemorySnapshot)


def with_extensions(result: RetrievalResult, membership: Membership) -> RetrievalResult:
    if not {episode.episode_id for episode in result.episodes}.issuperset(membership):
        raise ValueError("Snapshot references an episode outside the returned evidence")
    return result.model_copy(
        update={
            "episodes": [
                episode.model_copy(
                    update={
                        "source_revision_refs": list(
                            dict.fromkeys(
                                [*episode.source_revision_refs, *membership[episode.episode_id]]
                            )
                        ),
                    }
                )
                if episode.episode_id in membership
                else episode
                for episode in result.episodes
            ]
        }
    )


def result_digest(result: RetrievalResult) -> str:
    """Bind normalized ranking output while allowing a new audit reference on replay."""
    return canonical_hash(result.model_dump(mode="json", exclude={"audit_reference"}))


def save_snapshot(session: Session, scope: Scope, snapshot: StoredMemorySnapshot) -> None:
    payload = snapshot.model_dump_json()
    if len(payload.encode("utf-8")) > 8 * 1024 * 1024:
        raise DataError(503, "MEMORY_SNAPSHOT_LIMIT")
    core = snapshot.core if isinstance(snapshot, MemorySnapshotV2) else snapshot
    session.execute(
        text(
            "INSERT INTO memory_retrieval_snapshots "
            "(id,study_id,patient_id,captured_at,expires_at,digest,manifest) VALUES "
            "(:id,:study,:patient,:captured,:expires,:digest,CAST(:manifest AS jsonb))"
        ),
        {
            "id": core.id,
            "study": scope.study_id,
            "patient": scope.patient_id,
            "captured": core.captured_at,
            "expires": core.expires_at,
            "digest": snapshot.digest(),
            "manifest": payload,
        },
    )


def load_snapshot(session: Session, scope: Scope, identity: UUID) -> StoredMemorySnapshot:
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
    snapshot = _manifest.validate_python(row["manifest"])
    core = snapshot.core if isinstance(snapshot, MemorySnapshotV2) else snapshot
    if (
        core.id != identity
        or core.study_id != scope.study_id
        or core.patient_id != scope.patient_id
        or core.captured_at != row["captured_at"]
        or core.expires_at != row["expires_at"]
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
