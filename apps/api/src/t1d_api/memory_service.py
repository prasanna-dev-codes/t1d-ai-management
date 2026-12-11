"""Authorized Phase 05 orchestration. No client-supplied medical snapshot is trusted."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from math import isclose
from typing import Final, Literal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from t1d_memory.contracts import (
    DEFINITION,
    Event,
    RebuildResult,
    RetrievalRequest,
    RetrievalResult,
    SnapshotCaptureRequest,
    SnapshotRetrievalResult,
)
from t1d_memory.episodes import build_episodes, definition_hash, foods_and_nutrients
from t1d_memory.graph import GraphIndex, GraphUnavailable
from t1d_memory.ranking import EMBEDDING_VERSION, cosine, embed, rank

from t1d_api.auth import Principal
from t1d_api.contracts import Role
from t1d_api.data.errors import DataError
from t1d_api.data.service import audit, failure_audit
from t1d_api.db.session import Database, Scope, authorize
from t1d_api.memory_extension_store import extension_membership, read_extensions, verify_extensions
from t1d_api.memory_release import lock_memory_evidence
from t1d_api.memory_snapshots import (
    MemorySnapshot,
    MemorySnapshotV2,
    RankingInputs,
    StoredMemorySnapshot,
    committed_cutoff,
    load_snapshot,
    result_digest,
    save_snapshot,
    verify_sources,
    with_extensions,
)
from t1d_api.memory_store import (
    episode_canonical_events,
    load_episodes,
    replace_episodes,
    vector_scores,
)

_RANKING_VERSION: Final = "nutrient-food-weights-v1"
# Proposed only for the isolated synthetic trial. See the retention decision in the handoff.


def principal_check(scope: Scope, principal: Principal) -> None:
    if principal.expires_at <= datetime.now(UTC):
        raise DataError(401, "UNAUTHENTICATED")
    if principal.subject_id != scope.actor_id or not principal.roles.intersection(
        {Role.RESEARCHER, Role.CLINICIAN}
    ):
        raise DataError(404, "RESOURCE_UNAVAILABLE")


class MemoryService:
    def __init__(
        self,
        database: Database | None,
        graph: GraphIndex | None = None,
        *,
        snapshot_ttl_seconds: int = 86400,
    ) -> None:
        self.db = database
        self.graph = graph
        self.snapshot_ttl = timedelta(seconds=snapshot_ttl_seconds)

    def database(self) -> Database:
        if self.db is None:
            raise DataError(503, "DATABASE_UNAVAILABLE")
        self.db.check()
        return self.db

    def rejection(self, scope: Scope, correlation: UUID, code: str) -> None:
        if self.db is not None:
            failure_audit(
                self.db,
                scope.actor_id,
                "history",
                "RESOURCE_UNAVAILABLE"
                if code == "RESOURCE_UNAVAILABLE"
                else "DATABASE_UNAVAILABLE",
                correlation,
            )

    def rebuild(self, scope: Scope, principal: Principal, correlation: UUID) -> RebuildResult:
        try:
            principal_check(scope, principal)
            db = self.database()
            run_id = uuid4()
            with db.sessions.begin() as session:
                authorize(session, scope, True)
                # Serialize before snapshot selection, not only before insertion.
                session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                    {"key": f"memory:{scope.study_id}:{scope.patient_id}"},
                )
                cutoff = committed_cutoff(session)
                events = episode_canonical_events(session, scope, cutoff)
                episodes, skipped = build_episodes(events, cutoff, scope.study_id, scope.patient_id)
                migration = session.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one()
                if migration not in {
                    "0003_memory",
                    "0004_memory_snapshots",
                    "0005_patient_extensions",
                    "0006_food_references",
                    "0007_forecast_manifests",
                }:
                    lock_memory_evidence(session, scope, [event.id for event in events], fresh=True)
                if episode_canonical_events(session, scope, cutoff) != events:
                    raise DataError(503, "MEMORY_SNAPSHOT_CHANGED")
                inserted, retained, tombstoned, watermark = replace_episodes(
                    session, scope, episodes
                )
                audit(
                    session,
                    scope,
                    "memory_rebuild",
                    "memory",
                    run_id,
                    correlation,
                    source_ref=DEFINITION.version,
                )
                principal_check(scope, principal)
                authorize(session, scope, True)
            graph_status: Literal["synchronized", "unavailable", "not_configured"] = (
                "not_configured"
            )
            if self.graph is not None:
                # Reauthorize after canonical commit. A failed remote update never
                # rolls back the authoritative tombstones or becomes a silent fallback.
                with db.sessions.begin() as session:
                    principal_check(scope, principal)
                    authorize(session, scope, True)
                    stored, state = load_episodes(session, scope, datetime.now(UTC))
                    if state != watermark:
                        raise GraphUnavailable()
                    try:
                        self.graph.replace(scope.study_id, scope.patient_id, stored, watermark)
                        graph_status = "synchronized"
                    except GraphUnavailable:
                        graph_status = "unavailable"
                    audit(
                        session,
                        scope,
                        "memory_graph_sync",
                        "memory",
                        run_id,
                        correlation,
                        source_ref=graph_status,
                    )
            return RebuildResult(
                run_id=run_id,
                definition_version=DEFINITION.version,
                inserted=inserted,
                retained=retained,
                tombstoned=tombstoned,
                skipped_meals=skipped,
                graph_status=graph_status,
                index_watermark=watermark,
            )
        except DataError as exc:
            self.rejection(scope, correlation, exc.code)
            raise
        except (SQLAlchemyError, ValueError, ValidationError, GraphUnavailable):
            self.rejection(scope, correlation, "DATABASE_UNAVAILABLE")
            raise DataError(503, "MEMORY_REBUILD_UNAVAILABLE") from None

    def retrieve(
        self, scope: Scope, principal: Principal, query: RetrievalRequest, correlation: UUID
    ) -> RetrievalResult:
        try:
            principal_check(scope, principal)
            if query.input_cutoff > datetime.now(UTC):
                raise DataError(422, "INVALID_TIMESTAMP")
            db = self.database()
            result_id = uuid4()
            with db.sessions.begin() as session:
                authorize(session, scope, False)
                events = episode_canonical_events(session, scope, query.input_cutoff)
                inputs = self.ranking_inputs(session, scope, query, events)
                result = self.rank_result(inputs, result_id, correlation)
                lock_memory_evidence(session, scope, [event.id for event in events], fresh=True)
                # Late arrivals/corrections known by cutoff and revocation are checked
                # again after derived search; no cached graph result grants access.
                final_events = episode_canonical_events(session, scope, query.input_cutoff)
                if final_events != events:
                    raise DataError(503, "MEMORY_SNAPSHOT_CHANGED")
                principal_check(scope, principal)
                authorize(session, scope, False)
                audit(
                    session,
                    scope,
                    "memory_retrieval",
                    "memory",
                    result_id,
                    correlation,
                    source_ref=query.retrieval_profile_version,
                )
                return result
        except DataError as exc:
            self.rejection(scope, correlation, exc.code)
            raise
        except GraphUnavailable:
            self.rejection(scope, correlation, "DATABASE_UNAVAILABLE")
            raise DataError(503, "MEMORY_GRAPH_UNAVAILABLE") from None
        except (SQLAlchemyError, ValueError, ValidationError):
            self.rejection(scope, correlation, "DATABASE_UNAVAILABLE")
            raise DataError(503, "MEMORY_RETRIEVAL_UNAVAILABLE") from None

    def ranking_inputs(
        self, session: Session, scope: Scope, query: RetrievalRequest, events: list[Event]
    ) -> RankingInputs:
        anchor = next(
            (e for e in events if e.kind == "meal" and e.id == query.anchor_meal_id), None
        )
        if anchor is None:
            raise DataError(404, "RESOURCE_UNAVAILABLE")
        content = foods_and_nutrients(anchor)
        if content is None:
            raise DataError(422, "MEMORY_ANCHOR_UNCONFIRMED")
        foods, nutrients = content
        rebuilt, _ = build_episodes(events, query.input_cutoff, scope.study_id, scope.patient_id)
        canonical = {e.id: e for e in rebuilt}
        stored, watermark = load_episodes(session, scope, query.input_cutoff)
        pool = [
            e
            for e in stored
            if e.anchor_id != anchor.id
            and e.id in canonical
            and e.model_dump(exclude={"available_at"})
            == canonical[e.id].model_dump(exclude={"available_at"})
        ]
        vectors, graphs = None, None
        if query.retrieval_profile_version != "structured-v1":
            vectors = vector_scores(session, scope, pool, foods, query.input_cutoff)
        if query.retrieval_profile_version == "hybrid-v1":
            if self.graph is None or watermark is None:
                raise GraphUnavailable()
            graphs = self.graph.similarities(
                scope.study_id,
                scope.patient_id,
                [str(e.id) for e in pool],
                foods,
                query.input_cutoff,
                watermark,
            )
        return RankingInputs(
            query=query,
            foods=foods,
            nutrients=nutrients,
            candidates=pool,
            vectors=vectors,
            graphs=graphs,
            watermark=watermark,
        )

    @staticmethod
    def rank_result(inputs: RankingInputs, identity: UUID, correlation: UUID) -> RetrievalResult:
        query = inputs.query
        evidence = rank(
            inputs.candidates,
            inputs.foods,
            inputs.nutrients,
            query.retrieval_profile_version,
            query.limit,
            inputs.vectors,
            inputs.graphs,
        )
        return RetrievalResult(
            retrieval_id=identity,
            status="evidence" if evidence else "abstained",
            input_cutoff=query.input_cutoff,
            retrieval_profile_version=query.retrieval_profile_version,
            definition_version=DEFINITION.version,
            definition_hash=definition_hash(DEFINITION),
            ranking_version=_RANKING_VERSION,
            embedding_version=None if inputs.vectors is None else EMBEDDING_VERSION,
            index_watermark=inputs.watermark
            if inputs.watermark is not None and inputs.watermark <= query.input_cutoff
            else None,
            episodes=evidence,
            reason_codes=[] if evidence else ["NO_ELIGIBLE_HISTORY"],
            warnings=[
                "RESEARCH_ONLY",
                "SIMILARITY_IS_NOT_PHYSIOLOGICAL_EQUIVALENCE",
                "SYNTHETIC_EVALUATION_ONLY",
            ],
            audit_reference=correlation,
        )

    @staticmethod
    def verify_scores(inputs: RankingInputs) -> None:
        vector = embed(inputs.foods) if inputs.vectors is not None else None
        foods = set(inputs.foods)
        for episode in inputs.candidates:
            key = str(episode.id)
            if vector is not None and inputs.vectors is not None:
                expected = cosine(vector, embed(episode.foods))
                if not isclose(inputs.vectors.get(key, -1), expected, abs_tol=1e-6):
                    raise DataError(503, "MEMORY_PROJECTION_INCONSISTENT")
            if inputs.graphs is not None:
                historical = set(episode.foods)
                expected = len(historical & foods) / len(historical | foods)
                if not isclose(inputs.graphs.get(key, -1), expected, abs_tol=1e-12):
                    raise DataError(503, "MEMORY_PROJECTION_INCONSISTENT")

    @contextmanager
    def snapshot_database(
        self, scope: Scope, principal: Principal, correlation: UUID
    ) -> Iterator[Database]:
        try:
            principal_check(scope, principal)
            yield self.database()
        except DataError as exc:
            self.rejection(scope, correlation, exc.code)
            raise
        except GraphUnavailable:
            self.rejection(scope, correlation, "DATABASE_UNAVAILABLE")
            raise DataError(503, "MEMORY_GRAPH_UNAVAILABLE") from None
        except (SQLAlchemyError, ValueError):
            self.rejection(scope, correlation, "DATABASE_UNAVAILABLE")
            raise DataError(503, "MEMORY_SNAPSHOT_UNAVAILABLE") from None

    def capture(
        self, scope: Scope, principal: Principal, request: SnapshotCaptureRequest, correlation: UUID
    ) -> SnapshotRetrievalResult:
        with self.snapshot_database(scope, principal, correlation) as db:
            with db.sessions.begin() as session:
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                cutoff = committed_cutoff(session)
                self.authorize_synthetic(session, scope)
                query = RetrievalRequest(input_cutoff=cutoff, **request.model_dump())
                events = episode_canonical_events(session, scope, cutoff)
                inputs = self.ranking_inputs(session, scope, query, events)
                extensions = read_extensions(session, scope, cutoff)
            self.verify_scores(inputs)
            identity = uuid4()
            result = self.rank_result(inputs, identity, correlation)
            core = MemorySnapshot(
                id=identity,
                study_id=scope.study_id,
                patient_id=scope.patient_id,
                captured_at=cutoff,
                expires_at=cutoff + self.snapshot_ttl,
                definition_hash=definition_hash(DEFINITION),
                ranking_version=_RANKING_VERSION,
                embedding_version=None if inputs.vectors is None else EMBEDDING_VERSION,
                result_sha256=result_digest(result),
                source_revision_ids=sorted(event.id for event in events),
                inputs=inputs,
            )
            refs, membership = extension_membership(result, scope, extensions)
            snapshot: StoredMemorySnapshot = core
            if refs:
                result = with_extensions(result, membership)
                snapshot = MemorySnapshotV2(
                    core=core,
                    extension_refs=refs,
                    episode_extensions=membership,
                    enriched_result_sha256=result_digest(result),
                )
            with db.sessions.begin() as session:
                self.authorize_synthetic(session, scope)
                lock_memory_evidence(session, scope, core.source_revision_ids, refs, fresh=True)
                if episode_canonical_events(session, scope, cutoff) != events:
                    raise DataError(503, "MEMORY_SNAPSHOT_CHANGED")
                stored, watermark = load_episodes(session, scope, cutoff)
                indexed = {episode.id: episode for episode in stored}
                if watermark != inputs.watermark or any(
                    indexed.get(episode.id) != episode for episode in inputs.candidates
                ):
                    raise DataError(503, "MEMORY_SNAPSHOT_CHANGED")
                current_extensions = read_extensions(session, scope, cutoff)
                if extension_membership(result, scope, current_extensions) != (refs, membership):
                    raise DataError(503, "MEMORY_SNAPSHOT_CHANGED")
                if refs:
                    verify_extensions(session, scope, cutoff, refs, fresh=True)
                verify_sources(session, scope, core.source_revision_ids, fresh=True)
                principal_check(scope, principal)
                save_snapshot(session, scope, snapshot)
                audit(session, scope, "memory_snapshot_capture", "memory", core.id, correlation)
            return self.snapshot_result(snapshot, result, "capture")

    def replay(
        self, scope: Scope, principal: Principal, identity: UUID, correlation: UUID
    ) -> SnapshotRetrievalResult:
        with self.snapshot_database(scope, principal, correlation) as db:
            with db.sessions.begin() as session:
                self.authorize_synthetic(session, scope)
                snapshot = load_snapshot(session, scope, identity)
                core = snapshot.core if isinstance(snapshot, MemorySnapshotV2) else snapshot
                if (
                    core.definition_hash != definition_hash(DEFINITION)
                    or core.ranking_version != _RANKING_VERSION
                    or core.embedding_version
                    != (None if core.inputs.vectors is None else EMBEDDING_VERSION)
                ):
                    raise DataError(503, "MEMORY_SNAPSHOT_UNAVAILABLE")
                result = self.rank_result(core.inputs, identity, correlation)
                if result_digest(result) != core.result_sha256:
                    raise DataError(503, "MEMORY_SNAPSHOT_UNAVAILABLE")
                refs = snapshot.extension_refs if isinstance(snapshot, MemorySnapshotV2) else ()
                lock_memory_evidence(session, scope, core.source_revision_ids, refs, fresh=False)
                if isinstance(snapshot, MemorySnapshotV2):
                    verify_extensions(
                        session, scope, core.captured_at, snapshot.extension_refs, fresh=False
                    )
                    result = with_extensions(result, snapshot.episode_extensions)
                    if result_digest(result) != snapshot.enriched_result_sha256:
                        raise DataError(503, "MEMORY_SNAPSHOT_UNAVAILABLE")
                verify_sources(session, scope, core.source_revision_ids, fresh=False)
                principal_check(scope, principal)
                unexpired = session.execute(
                    text("SELECT clock_timestamp()<:expires"), {"expires": core.expires_at}
                ).scalar_one()
                if not unexpired:
                    raise DataError(404, "MEMORY_SNAPSHOT_UNAVAILABLE")
                audit(session, scope, "memory_snapshot_replay", "memory", identity, correlation)
            return self.snapshot_result(snapshot, result, "replay")

    @staticmethod
    def authorize_synthetic(session: Session, scope: Scope) -> None:
        authorize(session, scope, False)
        synthetic = session.execute(
            text("SELECT synthetic FROM research_studies WHERE id=:study"),
            {"study": scope.study_id},
        ).scalar_one_or_none()
        if synthetic is not True:
            raise DataError(404, "RESOURCE_UNAVAILABLE")

    @staticmethod
    def snapshot_result(
        snapshot: StoredMemorySnapshot,
        result: RetrievalResult,
        operation: Literal["capture", "replay"],
    ) -> SnapshotRetrievalResult:
        core = snapshot.core if isinstance(snapshot, MemorySnapshotV2) else snapshot
        return SnapshotRetrievalResult(
            operation=operation,
            snapshot_id=core.id,
            snapshot_sha256=snapshot.digest(),
            anchor_meal_revision_id=core.inputs.query.anchor_meal_id,
            captured_at=core.captured_at,
            expires_at=core.expires_at,
            result=result,
        )
