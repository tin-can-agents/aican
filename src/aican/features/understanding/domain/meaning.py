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


def _ranking(scored: Sequence[tuple[float, Route]]) -> tuple[tuple[str, float], ...]:
    named = sorted(
        ((route.name, score) for score, route in scored),
        key=lambda pair: pair[1],
        reverse=True,
    )
    return tuple(named[:RANKED])


def meaning_of(scores: Sequence[float], routes: Sequence[Route]) -> Meaning:
    scored = tuple(zip(scores, routes, strict=True))
    ranking = _ranking(scored)
    passing = [(score, index) for index, (score, route) in enumerate(scored) if score >= route.threshold]
    if not passing:
        return Meaning(route=None, score=max(scores, default=0.0), stops=False, answers=False, ranking=ranking)
    score, index = max(passing)
    route = routes[index]
    return Meaning(route=index, score=score, stops=route.stops, answers=route.answers, ranking=ranking)


def words_in(text: str) -> int:
    return sum(1 for word in text.split() if any(character.isalnum() for character in word))


def certain(meaning: Meaning, routes: Sequence[Route], text: str) -> Meaning | TooFewWords:
    if meaning.route is None:
        return meaning
    route = routes[meaning.route]
    words = words_in(text)
    if words >= route.least_words:
        return meaning
    return TooFewWords(
        route=route.name,
        words=words,
        least=route.least_words,
        meaning=replace(meaning, route=None, stops=False, answers=False),
    )
