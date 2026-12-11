from aican_tool_description_cobra.domain.completion import cobra_candidates
from hypothesis import given
from hypothesis import strategies as st

WORDS = st.lists(
    st.from_regex(r"[a-z][a-z-]{0,8}", fullmatch=True).filter(lambda word: word not in {"help", "completion"})
)


@given(WORDS)
def test_every_command_cobra_lists_is_kept_in_its_order(words: list[str]) -> None:
    candidates = cobra_candidates("\n".join([*words, ":4"]))
    assert candidates is not None
    assert [each.word for each in candidates] == words


@given(st.text().filter(lambda text: ":" not in text))
def test_an_answer_without_a_directive_never_lists_a_command(text: str) -> None:
    assert cobra_candidates(text) is None
