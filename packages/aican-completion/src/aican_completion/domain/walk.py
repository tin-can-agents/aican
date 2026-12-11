from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable


class Candidate(Protocol):
    @property
    def word(self) -> str: ...
    @property
    def description(self) -> str: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    words: tuple[str, ...]
    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Walk:
    pending: tuple[Entry, ...]
    entries: tuple[Entry, ...]


def _below(words: tuple[str, ...], candidates: Iterable[Candidate]) -> tuple[Entry, ...]:
    return tuple(Entry(words=(*words, each.word), description=each.description) for each in candidates)


def started(top: Iterable[Candidate]) -> Walk:
    return Walk(pending=_below((), top), entries=())


def over(walk: Walk, largest: int) -> bool:
    return not walk.pending or len(walk.entries) >= largest


def question(walk: Walk, depth: int) -> tuple[str, ...] | None:
    words = walk.pending[0].words
    return words if len(words) < depth else None


def taken(walk: Walk, below: Iterable[Candidate]) -> Walk:
    entry, *rest = walk.pending
    return Walk(pending=(*_below(entry.words, below), *rest), entries=(*walk.entries, entry))
