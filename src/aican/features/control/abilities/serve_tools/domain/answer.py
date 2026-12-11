import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.control.domain.ports import Done, Failed

if TYPE_CHECKING:
    from aican.features.control.domain.ports import Outcome


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    text: str
    failed: bool


def failure(reason: str) -> Answer:
    return Answer(text=reason, failed=True)


def answer_of(outcome: Outcome) -> Answer:
    match outcome:
        case Done(value=None):
            return Answer(text="done", failed=False)
        case Done(value=value):
            return Answer(text=json.dumps(value), failed=False)
        case Failed(reason=reason):
            return failure(reason)
        case _:
            assert_never(outcome)
