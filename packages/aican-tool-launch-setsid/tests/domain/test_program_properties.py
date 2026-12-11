from aican_tool_launch_setsid.domain.program import program_of
from hypothesis import given
from hypothesis import strategies as st

WORDS = st.lists(st.text() | st.integers() | st.none())


@given(WORDS)
def test_a_program_is_launched_exactly_as_declared_or_not_at_all(argv: list[str | int | None]) -> None:
    program = program_of({"kind": "program-launch", "argv": argv})
    assert program in {(), tuple(argv)}


@given(WORDS.filter(lambda argv: any(not isinstance(word, str) for word in argv)))
def test_a_program_with_anything_but_words_is_not_launched(argv: list[str | int | None]) -> None:
    assert program_of({"kind": "program-launch", "argv": argv}) == ()
