from aican_tool_call.ports import Call
from aican_tool_call_argv.domain.program import program_of
from hypothesis import given
from hypothesis import strategies as st

WORDS = st.lists(st.text(st.characters(exclude_characters="\0")))


@given(WORDS)
def test_the_words_of_a_command_line_are_never_split_or_joined(words: list[str]) -> None:
    argv = ["/bin/a", *words]
    call = Call(action={"kind": "argv", "argv": argv}, parameters={}, arguments={}, instance=None)
    assert program_of(call) == tuple(argv)
