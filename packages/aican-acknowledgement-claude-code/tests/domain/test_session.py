import json
from typing import Final

from aican_acknowledgement_claude_code.domain.session import (
    SETTINGS,
    ClaudeCodeSetup,
    claude_code_argv,
    environment_of,
    message,
    paid_by_subscription,
    phrase_of,
)

SETUP: Final = ClaudeCodeSetup(
    executable="claude",
    model="haiku",
    effort="low",
    prompt="Acknowledge.",
    warm_up="Hello.",
    turns=2,
    timeout=5.0,
    warm_up_timeout=5.0,
    retry=0.005,
    grace=5.0,
)


def test_claude_code_runs_without_tools_hooks_slash_commands_nor_saved_sessions() -> None:
    assert claude_code_argv(SETUP) == [
        "claude",
        "--print",
        "--model",
        "haiku",
        "--effort",
        "low",
        "--system-prompt",
        "Acknowledge.",
        "--tools",
        "",
        "--setting-sources",
        "project",
        "--settings",
        SETTINGS,
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
    ]


def test_the_settings_turn_off_every_hook_and_thinking() -> None:
    assert json.loads(SETTINGS) == {"disableAllHooks": True, "alwaysThinkingEnabled": False}


def test_claude_code_gets_no_key_nor_token_from_the_environment() -> None:
    environ = {"HOME": "/home/me", "PATH": "/bin", "ANTHROPIC_API_KEY": "secret", "ANTHROPIC_AUTH_TOKEN": "secret"}
    assert environment_of(environ) == {"HOME": "/home/me", "PATH": "/bin"}


def test_words_are_sent_as_one_line_of_a_user_message() -> None:
    assert message("Where are we?") == b'{"type": "user", "message": {"role": "user", "content": "Where are we?"}}\n'


def test_a_session_paid_by_the_subscription_is_accepted() -> None:
    assert paid_by_subscription({"type": "system", "subtype": "init", "apiKeySource": "none"})


def test_a_session_paid_by_an_api_key_is_refused() -> None:
    assert not paid_by_subscription({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"})


def test_a_session_that_does_not_say_how_it_is_paid_is_refused() -> None:
    assert not paid_by_subscription({"type": "system", "subtype": "init"})


def test_the_phrase_is_the_result_of_a_successful_turn() -> None:
    assert phrase_of({"type": "result", "is_error": False, "result": "Go on."}) == "Go on."


def test_a_turn_in_error_gives_no_phrase() -> None:
    assert phrase_of({"type": "result", "is_error": True, "result": "Limit reached."}) is None


def test_a_turn_that_does_not_say_it_succeeded_gives_no_phrase() -> None:
    assert phrase_of({"type": "result", "result": "Go on."}) is None


def test_a_result_that_is_not_text_gives_no_phrase() -> None:
    assert phrase_of({"type": "result", "is_error": False, "result": 3}) is None
