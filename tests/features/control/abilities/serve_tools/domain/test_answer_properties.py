import json

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.serve_tools.domain.answer import answer_of
from aican.features.control.domain.ports import Done, Failed

VALUES = st.recursive(
    st.booleans() | st.integers() | st.text(),
    lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner),
    max_leaves=5,
)


@given(VALUES)
def test_every_value_comes_back_from_its_answer(value: object) -> None:
    assert json.loads(answer_of(Done(value=value)).text) == value


@given(st.text())
def test_a_failure_is_told_word_for_word(reason: str) -> None:
    assert answer_of(Failed(reason=reason)).text == reason
