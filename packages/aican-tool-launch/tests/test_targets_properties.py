from aican_tool_launch.targets import Refused, given_targets, target_refusal
from hypothesis import given
from hypothesis import strategies as st

WITHOUT_NUL = st.text().filter(lambda text: "\0" not in text)
SCHEMES = st.from_regex(r"[A-Za-z][A-Za-z0-9+.-]{0,8}", fullmatch=True)


def absolute(rest: str) -> str:
    return f"/{rest}"


def option(rest: str) -> str:
    return f"-{rest}"


def uri(scheme: str, rest: str) -> str:
    return f"{scheme}:{rest}"


TARGETS = st.lists(st.one_of(st.text(), WITHOUT_NUL.map(absolute), st.text().map(option)))


def options_taken(targets: list[str]) -> list[str]:
    taken = given_targets({"targets": targets})
    return [] if isinstance(taken, Refused) else [each for each in taken if each.startswith("-")]


@given(WITHOUT_NUL)
def test_every_absolute_path_is_a_target(rest: str) -> None:
    assert target_refusal(absolute(rest)) is None


@given(SCHEMES, WITHOUT_NUL.filter(bool))
def test_every_absolute_uri_is_a_target(scheme: str, rest: str) -> None:
    assert target_refusal(uri(scheme, rest)) is None


@given(st.text())
def test_nothing_that_looks_like_an_option_is_a_target(rest: str) -> None:
    assert target_refusal(option(rest)) is not None


@given(TARGETS)
def test_an_option_is_never_taken(targets: list[str]) -> None:
    assert options_taken(targets) == []
