from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

RANKED: Final = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class Route:
    name: str
    threshold: float
    least_words: int
    least_confidence: float | None
    stops: bool
    answers: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Meaning:
    route: int | None
    score: float
    stops: bool
    answers: bool
    ranking: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TooFewWords:
    route: str
    words: int
    least: int
    meaning: Meaning


@dataclass(frozen=True, slots=True, kw_only=True)
class TooUnsure:
    route: str
    confidence: float
    least: float
    meaning: Meaning


def _ranking(scored: Sequence[tuple[float, Route]]) -> tuple[tuple[str, float], ...]:
    named = sorted(
        ((route.name, score) for score, route in scored),
        key=lambda pair: pair[1],
        reverse=True,
    )
    return tuple(named[:RANKED])


def _held_by_a_stop(scored: Sequence[tuple[float, Route]]) -> bool:
    score, route = max(scored, key=lambda pair: pair[0])
    return route.stops and score < route.threshold


def meaning_of(scores: Sequence[float], routes: Sequence[Route]) -> Meaning:
    scored = tuple(zip(scores, routes, strict=True))
    ranking = _ranking(scored)
    passing = [(score, index) for index, (score, route) in enumerate(scored) if score >= route.threshold]
    if not passing or _held_by_a_stop(scored):
        return Meaning(route=None, score=max(scores, default=0.0), stops=False, answers=False, ranking=ranking)
    score, index = max(passing)
    route = routes[index]
    return Meaning(route=index, score=score, stops=route.stops, answers=route.answers, ranking=ranking)


def words_in(text: str) -> int:
    return sum(1 for word in text.split() if any(character.isalnum() for character in word))


def _demoted(meaning: Meaning) -> Meaning:
    return replace(meaning, route=None, stops=False, answers=False)


def _sure(meaning: Meaning, route: Route, confidence: float | None) -> Meaning | TooUnsure:
    if route.least_confidence is None or confidence is None or confidence >= route.least_confidence:
        return meaning
    return TooUnsure(route=route.name, confidence=confidence, least=route.least_confidence, meaning=_demoted(meaning))


def certain(
    meaning: Meaning, routes: Sequence[Route], text: str, confidence: float | None
) -> Meaning | TooFewWords | TooUnsure:
    if meaning.route is None:
        return meaning
    route = routes[meaning.route]
    words = words_in(text)
    if words < route.least_words:
        return TooFewWords(route=route.name, words=words, least=route.least_words, meaning=_demoted(meaning))
    return _sure(meaning, route, confidence)
