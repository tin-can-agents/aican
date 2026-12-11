from typing import Final

import pytest
from aican_assistant_acp.domain.action import Hidden, shown_action

HIDDEN: Final = Hidden(command="runs a command", search="searches the files", web="browses the web")


def test_a_shell_command_shows_as_a_command_run() -> None:
    assert shown_action("curl -H 'Authorization: Bearer abc' https://example.org", "execute", HIDDEN) == HIDDEN.command


def test_a_search_shows_as_a_search_of_the_files() -> None:
    assert shown_action('grep -n "password" config', "search", HIDDEN) == HIDDEN.search


def test_a_web_page_fetched_shows_as_a_browse_of_the_web() -> None:
    assert shown_action("Fetch https://example.org/?token=abc", "fetch", HIDDEN) == HIDDEN.web


def test_a_web_search_shows_as_a_browse_of_the_web() -> None:
    assert shown_action('Search "password reset abc"', "fetch", HIDDEN) == HIDDEN.web


def test_a_title_of_no_known_kind_shows_as_a_command_run() -> None:
    assert shown_action("deploy --token abc", None, HIDDEN) == HIDDEN.command


def test_a_title_of_a_kind_acp_does_not_list_shows_as_a_command_run() -> None:
    assert shown_action("deploy --token abc", "launch", HIDDEN) == HIDDEN.command


@pytest.mark.parametrize("kind", ["read", "edit", "delete", "move", "think", "switch_mode", "other"])
def test_a_tool_call_that_names_no_command_keeps_its_title(kind: str) -> None:
    assert shown_action("Read /home/me/notes.md", kind, HIDDEN) == "Read /home/me/notes.md"
