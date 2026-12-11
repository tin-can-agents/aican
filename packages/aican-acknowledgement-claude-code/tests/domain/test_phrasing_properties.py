from aican_acknowledgement_claude_code.domain.phrasing import skipped
from hypothesis import given
from hypothesis import strategies as st

ROUTES = st.sampled_from(["stop", "end", "question", "thanks"])
ROUTED = st.frozensets(ROUTES)


@given(st.one_of(st.none(), ROUTES), ROUTED)
def test_closed_skips_every_request(route: str | None, routed: frozenset[str]) -> None:
    assert skipped(closed=True, route=route, routed=routed) == "closed"


@given(st.one_of(st.none(), ROUTES), ROUTED)
def test_an_open_request_is_skipped_only_for_a_routed_route(route: str | None, routed: frozenset[str]) -> None:
    assert (skipped(closed=False, route=route, routed=routed) is None) == (route not in routed)
