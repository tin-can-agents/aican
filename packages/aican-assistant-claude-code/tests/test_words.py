from typing import Final

import pytest
from aican_assistant_claude_code.tool_hook import AFTER_A_STOP
from aican_assistant_claude_code.words import (
    SAY_IT,
    SAY_THE_RESULT,
    TOOLS_LEFT_AFTER_A_STOP,
    say_it,
    say_the_result,
    tools_left_after_a_stop,
)

LANGUAGES: Final = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")
TOOLS_NAMED: Final = frozenset(tool.removeprefix("mcp__voice__") for tool in AFTER_A_STOP)


def tools_named(text: str) -> frozenset[str]:
    return frozenset(tool for tool in TOOLS_NAMED if tool in text)


def test_the_tools_left_after_a_stop_are_said_in_the_nine_languages_of_the_bridge() -> None:
    assert tuple(sorted(TOOLS_LEFT_AFTER_A_STOP)) == LANGUAGES


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_each_tool_left_after_a_stop(language: str) -> None:
    assert tools_named(tools_left_after_a_stop(language)) == TOOLS_NAMED


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_left_after_a_stop(language: str) -> None:
    assert "mcp__tool-" in tools_left_after_a_stop(language)


def test_a_language_without_words_of_its_own_gets_the_english_ones() -> None:
    assert tools_left_after_a_stop("xx") == tools_left_after_a_stop("en")


def test_the_english_words_say_which_tools_still_run() -> None:
    assert tools_left_after_a_stop("en").startswith("The tools that still run are reply, TaskStop")


def test_the_request_to_say_an_unsaid_turn_is_made_in_the_nine_languages_of_the_bridge() -> None:
    assert tuple(sorted(SAY_IT)) == LANGUAGES


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_asks_to_say_it_with_reply(language: str) -> None:
    assert "reply" in say_it(language)


def test_a_language_without_its_own_request_to_say_it_gets_the_english_one() -> None:
    assert say_it("xx") == say_it("en")


def test_the_english_request_says_the_text_was_not_heard() -> None:
    assert say_it("en").startswith("This turn wrote text without saying it with reply")


def test_the_request_to_say_a_works_result_is_made_in_the_nine_languages_of_the_bridge() -> None:
    assert tuple(sorted(SAY_THE_RESULT)) == LANGUAGES


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_asks_to_say_the_result_with_reply(language: str) -> None:
    assert "reply" in say_the_result(language)


def test_a_language_without_its_own_request_to_say_the_result_gets_the_english_one() -> None:
    assert say_the_result("xx") == say_the_result("en")


def test_the_english_request_lets_an_intermediate_step_end_in_silence() -> None:
    assert say_the_result("en").endswith("If it is only an intermediate step, end the turn without writing anything.")
