import json
from typing import Final

from aican_tool_call_dbus.domain.answers import Answer, json_value
from hypothesis import given
from hypothesis import strategies as st

KEYS: Final[st.SearchStrategy[int | str]] = st.one_of(st.integers(), st.text())
SCALARS = st.one_of(st.booleans(), st.integers(), st.floats(allow_nan=False), st.text())


def answers(inside: st.SearchStrategy[Answer]) -> st.SearchStrategy[Answer]:
    return st.one_of(st.lists(inside), st.dictionaries(KEYS, inside), st.binary())


@given(st.recursive(SCALARS, answers))
def test_every_answer_comes_back_as_json_reads_it(answer: Answer) -> None:
    assert json.loads(json.dumps(json_value(answer))) == json_value(answer)
