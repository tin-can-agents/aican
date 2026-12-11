from aican_tool_description_argcomplete.domain.completion import argcomplete_candidates, argcomplete_environment
from hypothesis import given
from hypothesis import strategies as st


@given(st.text())
def test_an_option_is_never_a_command(output: str) -> None:
    assert [each for each in argcomplete_candidates(output) if each.word.startswith("-")] == []


@given(st.text(), st.text())
def test_the_end_of_the_line_is_completed(line: str, output: str) -> None:
    assert argcomplete_environment(line, output)["COMP_POINT"] == str(len(line))
