import json

from aican_acknowledgement_claude_code.domain.session import (
    KEPT_ENVIRONMENT,
    environment_of,
    message,
    phrase_of,
)
from hypothesis import given
from hypothesis import strategies as st

NAMES = st.sampled_from([*KEPT_ENVIRONMENT, "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "SSH_AUTH_SOCK"])
ENVIRONS = st.dictionaries(NAMES, st.text())
RESULTS = st.one_of(st.none(), st.integers(), st.text())
ERRORS = st.one_of(st.none(), st.booleans(), st.integers())


@given(ENVIRONS)
def test_only_the_kept_variables_reach_claude_code(environ: dict[str, str]) -> None:
    assert environment_of(environ).keys() <= set(KEPT_ENVIRONMENT)


@given(ENVIRONS)
def test_a_kept_variable_reaches_claude_code_unchanged(environ: dict[str, str]) -> None:
    kept = environment_of(environ)
    assert kept == {key: environ[key] for key in kept}


@given(st.text())
def test_a_message_is_one_line_that_carries_the_words(words: str) -> None:
    assert json.loads(message(words).decode().removesuffix("\n"))["message"]["content"] == words


@given(st.text())
def test_a_message_ends_its_only_line(words: str) -> None:
    assert message(words).count(b"\n") == 1


@given(ERRORS, RESULTS)
def test_a_phrase_is_only_ever_the_text_of_the_result(is_error: object, result: object) -> None:
    assert phrase_of({"is_error": is_error, "result": result}) in {None, result}
