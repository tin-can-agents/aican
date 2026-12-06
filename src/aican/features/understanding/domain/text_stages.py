from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence


class TextStage[R](Protocol):
    def __call__(self, words: str, /) -> str | R | None: ...


def through[R](stages: Sequence[TextStage[R]], words: str) -> str | R | None:
    passed = words
    for stage in stages:
        outcome = stage(passed)
        if not isinstance(outcome, str):
            return outcome
        passed = outcome
    return passed
