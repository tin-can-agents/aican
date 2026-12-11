from aican_tool_description.tools import Tool
from aican_tool_description_mcp.domain.server import server_of
from hypothesis import given
from hypothesis import strategies as st


@given(st.text(), st.lists(st.text()))
def test_every_server_declared_is_read_as_it_is(command: str, args: list[str]) -> None:
    server = server_of(Tool(alias="a", command=None, declared={"mcp": {"command": command, "args": args}}))
    assert server is not None
    assert (server.command, list(server.args)) == (command, args)
