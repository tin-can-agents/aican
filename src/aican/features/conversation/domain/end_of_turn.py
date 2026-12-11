from dataclasses import dataclass
from enum import Enum
from typing import Final, assert_never

SENTENCE_ENDS: Final = (".", "!", "?", "؟", "।")
TRAILS_OFF: Final = ("..", "…")
CLOSING_MARKS: Final = " \t\r\n\"'»”)]"


class Combination(Enum):
    FIRST_WINS = "first_wins"
    ALL_AGREE = "all_agree"


@dataclass(frozen=True, slots=True, kw_only=True)
class EndRule:
    silence: float
    turn_probability: float | None
    complete_text: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class EndOfTurn:
    rules: tuple[EndRule, ...]
    combine: Combination
    settle: float


def is_complete(text: str) -> bool:
    said = text.rstrip(CLOSING_MARKS)
    return said.endswith(SENTENCE_ENDS) and not said.endswith(TRAILS_OFF)


def _is_confident(rule: EndRule, probability: float | None) -> bool:
    if rule.turn_probability is None:
        return True
    return probability is not None and probability > rule.turn_probability


def _holds(rule: EndRule, text: str, probability: float | None) -> bool:
    return _is_confident(rule, probability) and (is_complete(text) or not rule.complete_text)


def silence_before_the_end(end_of_turn: EndOfTurn, text: str, probability: float | None) -> float:
    holding = tuple(rule.silence for rule in end_of_turn.rules if _holds(rule, text, probability))
    match end_of_turn.combine:
        case Combination.FIRST_WINS:
            return next(iter(holding), end_of_turn.settle)
        case Combination.ALL_AGREE if len(holding) == len(end_of_turn.rules):
            return max(holding, default=end_of_turn.settle)
        case Combination.ALL_AGREE:
            return end_of_turn.settle
        case _:
            assert_never(end_of_turn.combine)
