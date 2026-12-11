from aican_completion.domain.environment import neutral
from hypothesis import given
from hypothesis import strategies as st

NAMES = st.sampled_from(["PATH", "HOME", "DISPLAY", "SSH_AUTH_SOCK", "LANG", "TERM"]) | st.text(min_size=1)
ENVIRONMENTS = st.dictionaries(NAMES, st.text())
NEUTRAL = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "NO_COLOR": "1", "TERM": "dumb"}


def inherited(environment: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in neutral(environment).items() if name not in NEUTRAL}


def fixed(environment: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in neutral(environment).items() if name in NEUTRAL}


@given(ENVIRONMENTS)
def test_a_program_inherits_nothing_but_the_path_and_the_home(environment: dict[str, str]) -> None:
    assert inherited(environment).keys() <= {"PATH", "HOME"}


@given(ENVIRONMENTS)
def test_the_locale_the_colour_and_the_terminal_never_come_from_the_environment(environment: dict[str, str]) -> None:
    assert fixed(environment) == NEUTRAL


@given(ENVIRONMENTS)
def test_what_is_inherited_keeps_its_value(environment: dict[str, str]) -> None:
    assert inherited(environment).items() <= environment.items()
