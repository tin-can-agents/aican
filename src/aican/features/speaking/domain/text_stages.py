from dataclasses import dataclass
from functools import reduce
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, slots=True, kw_only=True)
class Trimmed:
    kept: str
    removed: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Passed:
    text: str
    trims: tuple[Trimmed, ...]


class TextStage(Protocol):
    def __call__(self, text: str, /) -> str | Trimmed: ...


def _passed(passed: Passed, stage: TextStage) -> Passed:
    match stage(passed.text):
        case Trimmed(kept=kept) as trimmed if kept.strip():
            return Passed(text=kept, trims=(*passed.trims, trimmed))
        case Trimmed():
            return passed
        case text:
            return Passed(text=text, trims=passed.trims)


def through(stages: Sequence[TextStage], text: str) -> Passed:
    return reduce(_passed, stages, Passed(text=text, trims=()))
