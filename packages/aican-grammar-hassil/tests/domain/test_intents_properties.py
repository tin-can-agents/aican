from typing import Final

from aican_grammar_hassil.domain.intents import heard_intent
from hypothesis import given
from hypothesis import strategies as st

VALUES: Final = st.dictionaries(st.text(), st.one_of(st.text(), st.integers(), st.floats(allow_nan=False)))


@given(st.text(), VALUES)
def test_every_number_heard_is_a_slot_and_nothing_else_is(name: str, values: dict[str, str | float]) -> None:
    numbers = {slot: value for slot, value in values.items() if not isinstance(value, str)}
    assert dict(heard_intent(name, values).slots) == {slot: float(value) for slot, value in numbers.items()}


@given(st.text(), VALUES)
def test_an_intent_keeps_its_name(name: str, values: dict[str, str | float]) -> None:
    assert heard_intent(name, values).name == name
