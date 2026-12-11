from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Final

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    NotAnOrder,
    OnChannel,
    Order,
    Unnamed,
    level_intents,
    recognized,
    words_of,
)
from aican.features.control.abilities.recognize_orders.domain.standards import asked_by

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent
    from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire
    from aican.features.control.abilities.recognize_orders.domain.standards import Standards

DIGITS: Final = 4


@dataclass(frozen=True, slots=True, kw_only=True)
class Approximation:
    sentence: str
    score: float


def _ratio(heard: str, meant: str) -> float:
    return SequenceMatcher(None, heard, meant).ratio()


def likeness(heard: str, sentence: str) -> float:
    said, meant = words_of(heard).split(), words_of(sentence).split()
    if not said or len(said) != len(meant):
        return 0.0
    word_by_word = sum(_ratio(word, meant[place]) for place, word in enumerate(said)) / len(said)
    return round(min(_ratio(" ".join(said), " ".join(meant)), word_by_word), DIGITS)


def closest(heard: str, sentences: Iterable[str], least: float) -> Approximation | None:
    scored = (Approximation(sentence=sentence, score=likeness(heard, sentence)) for sentence in sentences)
    best = max(scored, key=lambda each: each.score, default=None)
    return best if best is not None and best.score >= least else None


def approximable(intent: str, standards: Standards) -> bool:
    found = asked_by(standards, intent)
    return intent in level_intents() or (found is not None and found.order.undoing is not None)


def approximated(
    intent: Intent | None, sentence: str, repertoire: Repertoire
) -> Order | Unnamed | OnChannel | NotAnOrder:
    if intent is None or not approximable(intent.name, repertoire.standards):
        return NotAnOrder()
    recognition = recognized(sentence, intent, repertoire)
    return recognition if isinstance(recognition, Order | Unnamed | OnChannel) else NotAnOrder()
