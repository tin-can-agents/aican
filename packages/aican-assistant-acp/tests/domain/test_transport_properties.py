from aican_assistant_acp.domain.transport import Transport, Unreachable, transport
from hypothesis import given
from hypothesis import strategies as st


@given(over_http=st.booleans())
def test_mcp_over_acp_is_always_preferred(*, over_http: bool) -> None:
    assert transport(over_acp=True, over_http=over_http) == Transport.ACP


@given(over_acp=st.booleans(), over_http=st.booleans())
def test_an_agent_is_unreachable_only_when_it_takes_no_transport_of_the_bridge(
    *, over_acp: bool, over_http: bool
) -> None:
    unreachable = isinstance(transport(over_acp=over_acp, over_http=over_http), Unreachable)
    assert unreachable == (not over_acp and not over_http)
