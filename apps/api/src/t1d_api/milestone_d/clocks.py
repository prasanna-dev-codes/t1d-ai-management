"""Clock evidence parsing adapted from Archit’s Milestone D handoff."""

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})?"
)


class ClockProblem(ValueError):
    pass


def parse_clock(raw: str, zone: ZoneInfo | None) -> datetime:
    if not _TIMESTAMP.fullmatch(raw):
        raise ClockProblem("INVALID_TIMESTAMP")
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ClockProblem("INVALID_TIMESTAMP") from exc
    if stamp.utcoffset() is not None:
        if zone is not None and stamp.astimezone(zone).replace(tzinfo=None) != stamp.replace(
            tzinfo=None
        ):
            raise ClockProblem("CLOCK_EVIDENCE_CONFLICT")
        return stamp
    if zone is None:
        raise ClockProblem("TIMEZONE_UNAVAILABLE")
    candidates = {
        stamp.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        for fold in (0, 1)
        if stamp.replace(tzinfo=zone, fold=fold)
        .astimezone(UTC)
        .astimezone(zone)
        .replace(tzinfo=None)
        == stamp
    }
    if len(candidates) != 1:
        raise ClockProblem("AMBIGUOUS_CLOCK" if candidates else "NONEXISTENT_CLOCK")
    return datetime.fromisoformat(next(iter(candidates)).astimezone(zone).isoformat())
