"""Independent reviewed catalogue domain; no persistence or wire contract."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from unicodedata import normalize

Review = Literal["provisional", "approved", "withdrawn"]


class Revision(Protocol):
    @property
    def identity(self) -> str: ...
    @property
    def revision(self) -> int: ...
    @property
    def available_at(self) -> datetime: ...


def require_clock(value: datetime) -> None:
    if value.utcoffset() is None:
        raise ValueError("Explicit timezone required")


class History[T: Revision]:
    def __init__(self) -> None:
        self._entries: dict[str, tuple[T, ...]] = {}

    def append(self, entry: T, *, predecessor: int | None) -> None:
        require_clock(entry.available_at)
        chain = self._entries.get(entry.identity, ())
        latest = chain[-1] if chain else None
        if (latest.revision if latest else None) != predecessor:
            raise ValueError("STALE_PREDECESSOR")
        if not entry.identity.strip() or entry.revision != (latest.revision + 1 if latest else 1):
            raise ValueError("INVALID_REVISION")
        if latest and entry.available_at < latest.available_at:
            raise ValueError("INVALID_AVAILABILITY")
        self._entries[entry.identity] = (*chain, entry)

    def revision(self, identity: str, number: int) -> T | None:
        chain = self._entries.get(identity, ())
        return chain[number - 1] if 1 <= number <= len(chain) else None

    def at(self, identity: str, cutoff: datetime) -> T | None:
        require_clock(cutoff)
        return next(
            (
                entry
                for entry in reversed(self._entries.get(identity, ()))
                if entry.available_at <= cutoff
            ),
            None,
        )

    def identities(self) -> tuple[str, ...]:
        return tuple(sorted(self._entries))


@dataclass(frozen=True)
class FoodRevision:
    identity: str
    revision: int
    available_at: datetime
    name: str
    aliases: tuple[str, ...]
    locale: str
    preparation: str
    ingredient_scope: str
    review: Review
    source: str
    reviewer: str | None = None

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (
                self.name,
                self.locale,
                self.preparation,
                self.ingredient_scope,
                self.source,
            )
        ):
            raise ValueError("Food identity provenance is incomplete")
        if self.review != "provisional" and not (self.reviewer or "").strip():
            raise ValueError("Reviewed identities require an actor")


def _key(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


@dataclass(frozen=True)
class SearchResult:
    status: Literal["matched", "ambiguous", "unavailable"]
    candidates: tuple[FoodRevision, ...]


def search(
    catalogue: History[FoodRevision], query: str, locale: str, cutoff: datetime
) -> SearchResult:
    key = _key(query)
    matches = []
    for identity in catalogue.identities():
        food = catalogue.at(identity, cutoff)
        if food and food.review == "approved" and _key(food.locale) == _key(locale):
            if key and key in {_key(name) for name in (food.name, *food.aliases)}:
                matches.append(food)
    return SearchResult(
        "ambiguous" if len(matches) > 1 else "matched" if matches else "unavailable",
        tuple(matches),
    )
