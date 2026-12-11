from typing import Final

from aican_acknowledgement_claude_code.domain.phrasing import skipped

ROUTED: Final = frozenset({"stop", "end"})


def test_words_of_any_other_route_are_phrased() -> None:
    assert skipped(closed=False, route="question", routed=ROUTED) is None


def test_words_without_a_route_are_phrased() -> None:
    assert skipped(closed=False, route=None, routed=ROUTED) is None


def test_words_of_a_routed_route_are_kept_by_the_router() -> None:
    assert skipped(closed=False, route="stop", routed=ROUTED) == "kept by the router"


def test_nothing_is_phrased_once_closed() -> None:
    assert skipped(closed=True, route="stop", routed=ROUTED) == "closed"
