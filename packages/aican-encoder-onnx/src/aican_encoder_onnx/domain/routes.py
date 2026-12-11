from itertools import accumulate, pairwise
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

type Span = tuple[int, int]

FARTHEST: Final = -1.0


def sentences(routes: Sequence[Sequence[str]]) -> list[str]:
    return [sentence for route in routes for sentence in route]


def spans(routes: Sequence[Sequence[str]]) -> tuple[Span, ...]:
    return tuple(pairwise(accumulate(map(len, routes), initial=0)))


def closest(similarities: Sequence[float], spans: Sequence[Span]) -> list[float]:
    return [max((FARTHEST, *similarities[start:end])) for start, end in spans]
