from aican_assistant.ports import ToolServer
from aican_assistant_acp.domain.servers import Named, Shared, Unnamed, named, server_name, title_prefix


def server(name: str) -> ToolServer:
    return ToolServer(name=name, command="serve", args=())


def test_a_server_is_named_after_its_tool_in_letters_and_digits() -> None:
    assert server_name("My Notes 2") == "tool-my-notes-2"


def test_a_tool_without_letters_or_digits_gives_no_name() -> None:
    assert server_name("…") == ""


def test_every_server_is_named() -> None:
    assert named((server("notes"), server("VLC"))) == (
        Named(name="tool-notes", server=server("notes")),
        Named(name="tool-vlc", server=server("VLC")),
    )


def test_a_tool_that_gives_no_name_is_told() -> None:
    assert named((server("notes"), server("…"))) == Unnamed(alias="…")


def test_two_tools_that_would_share_a_server_are_told() -> None:
    assert named((server("my notes"), server("My-Notes"))) == Shared(
        first="my notes", second="My-Notes", name="tool-my-notes"
    )


def test_the_title_of_a_tool_of_a_server_starts_with_the_pattern_of_the_settings() -> None:
    assert title_prefix("mcp__{server}__", "tool-notes") == "mcp__tool-notes__"
