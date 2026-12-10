from aican_assistant_acp.domain.transport import Transport, Unreachable, transport


def test_an_agent_that_takes_mcp_over_acp_is_reached_over_acp() -> None:
    assert transport(over_acp=True, over_http=True) == Transport.ACP


def test_an_agent_that_takes_mcp_over_http_only_is_reached_over_http() -> None:
    assert transport(over_acp=False, over_http=True) == Transport.HTTP


def test_an_agent_that_takes_neither_cannot_be_reached() -> None:
    assert transport(over_acp=False, over_http=False) == Unreachable()
