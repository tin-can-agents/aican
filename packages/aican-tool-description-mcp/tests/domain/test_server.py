import pytest
from aican_tool_description.tools import Server, Tool
from aican_tool_description_mcp.domain.server import server_of


def tool(declared: dict[str, object]) -> Tool:
    return Tool(alias="chrono", command=None, declared=declared)


def test_a_declared_server_is_read_with_its_arguments() -> None:
    assert server_of(tool({"mcp": {"command": "chrono", "args": ["serve"]}})) == Server(
        command="chrono", args=("serve",)
    )


@pytest.mark.parametrize(
    "declared",
    [
        {},
        {"dbus": "org.example.Chrono"},
        {"mcp": "chrono"},
        {"mcp": {"args": []}},
        {"mcp": {"command": "chrono"}},
        {"mcp": {"command": "chrono", "args": "serve"}},
    ],
)
def test_anything_else_declares_no_server(declared: dict[str, object]) -> None:
    assert server_of(tool(declared)) is None
