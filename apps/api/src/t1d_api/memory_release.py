"""Serialize protected memory release with current source and product approval."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from t1d_api.data.errors import DataError
from t1d_api.db.session import Scope
from t1d_api.memory_extension_evidence import ExtensionReference
from t1d_api.milestone_d.settings_resolution import lock_records


def lock_memory_evidence(
    session: Session,
    scope: Scope,
    canonical_ids: list[UUID],
    extensions: tuple[ExtensionReference, ...] = (),
    *,
    fresh: bool,
) -> None:
    """Use after patient authorization and before verifying frozen membership."""
    params = {"study": scope.study_id, "patient": scope.patient_id}
    rows = session.execute(
        text(
            "SELECT source_ref,source_version FROM event_revisions "
            "WHERE study_id=:study AND patient_id=:patient AND id=ANY(CAST(:ids AS uuid[]))"
        ),
        {**params, "ids": canonical_ids},
    ).all()
    pairs = {(row.source_ref, row.source_version) for row in rows}
    pairs.update((ref.source_ref, ref.source_version) for ref in extensions)
    keys = [{"source_ref": ref, "source_version": version} for ref, version in sorted(pairs)]
    if (
        len(rows) != len(canonical_ids)
        or not session.execute(
            text("SELECT public.t1d_lock_scoped_sources(:study,:patient,CAST(:keys AS jsonb))"),
            {**params, "keys": json.dumps(keys)},
        ).scalar_one()
    ):
        raise DataError(503, "MEMORY_SNAPSHOT_CHANGED" if fresh else "MEMORY_SNAPSHOT_UNAVAILABLE")
    # Milestone D product writes take this same advisory lock after patient authorization.
    if any(ref.product_revision is not None for ref in extensions):
        lock_records(session, scope, "insulin")
