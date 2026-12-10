"""Patient-scoped SQL repository; current access is checked at its boundary."""

import base64
import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select, tuple_
from sqlalchemy.orm import Session, aliased

from t1d_api.data.errors import DataError
from t1d_api.data.schemas import Kind
from t1d_api.db.models import EventRevision
from t1d_api.db.session import Scope, authorize


class EventRepository:
    def __init__(self, session: Session, scope: Scope) -> None:
        self.session = session
        self.scope = scope

    def history(
        self,
        kind: Kind,
        cutoff: datetime,
        limit: int,
        cursor: str | None,
        *,
        include_quarantined: bool = False,
        event_start: datetime | None = None,
        event_end: datetime | None = None,
        event_windows: tuple[tuple[datetime, datetime], ...] = (),
    ) -> list[EventRevision]:
        session, scope = self.session, self.scope
        authorize(session, scope, False)
        end = cutoff if event_end is None else event_end
        if end > cutoff or (event_start is not None and event_start > end):
            raise ValueError("Invalid canonical history window")
        # Resolve the latest known revision across the entire identity before
        # applying eligibility. The ordered, correlated lookup uses the existing
        # scoped identity/revision index and avoids ranking an entire patient history.
        newer = aliased(EventRevision)
        latest_id = (
            select(newer.id)
            .where(
                newer.study_id == EventRevision.study_id,
                newer.patient_id == EventRevision.patient_id,
                newer.kind == EventRevision.kind,
                newer.source_ref == EventRevision.source_ref,
                newer.stream_ref == EventRevision.stream_ref,
                newer.source_event_ref == EventRevision.source_event_ref,
                newer.available_at <= cutoff,
            )
            .order_by(newer.revision.desc())
            .limit(1)
            .correlate(EventRevision)
            .scalar_subquery()
        )
        query = select(EventRevision).where(
            EventRevision.study_id == scope.study_id,
            EventRevision.patient_id == scope.patient_id,
            EventRevision.kind == kind,
            EventRevision.available_at <= cutoff,
            EventRevision.event_time <= end,
            EventRevision.id == latest_id,
        )
        if event_start is not None:
            query = query.where(EventRevision.event_time >= event_start)
        if event_windows:
            if len(event_windows) > 32 or any(
                start > stop or stop > cutoff for start, stop in event_windows
            ):
                raise ValueError("Invalid episode source windows")
            query = query.where(
                or_(
                    *(
                        EventRevision.event_time.between(start, stop)
                        for start, stop in event_windows
                    )
                )
            )
        if not include_quarantined:
            query = query.where(EventRevision.quality_state != "quarantined")
        if cursor:
            try:
                if len(cursor) > 512:
                    raise ValueError()
                value = json.loads(base64.urlsafe_b64decode(cursor.encode()))
                when = datetime.fromisoformat(value["time"])
                if when.tzinfo is None:
                    raise ValueError()
                query = query.where(
                    tuple_(EventRevision.event_time, EventRevision.id) > (when, UUID(value["id"]))
                )
            except (ValueError, KeyError, TypeError) as exc:
                raise DataError(422, "INVALID_INPUT") from exc
        rows = list(
            session.scalars(
                query.order_by(EventRevision.event_time, EventRevision.id).limit(limit + 1)
            )
        )
        return rows
