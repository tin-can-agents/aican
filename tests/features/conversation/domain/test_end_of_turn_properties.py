from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn, EndRule, silence_before_the_end

SILENCES = st.floats(min_value=0.0, max_value=10.0)
PROBABILITIES = st.floats(min_value=0.0, max_value=1.0)
RULES = st.builds(EndRule, silence=SILENCES, turn_probability=st.none() | PROBABILITIES, complete_text=st.booleans())
ENDS = st.builds(
    EndOfTurn, rules=st.lists(RULES, max_size=4).map(tuple), combine=st.sampled_from(Combination), settle=SILENCES
)


@given(ENDS, st.text(), st.none() | PROBABILITIES)
def test_the_silence_is_always_one_the_settings_name(end: EndOfTurn, text: str, probability: float | None) -> None:
    assert silence_before_the_end(end, text, probability) in {end.settle, *(rule.silence for rule in end.rules)}


@given(ENDS, st.text(), st.none() | PROBABILITIES)
def test_without_rules_the_settle_always_decides(end: EndOfTurn, text: str, probability: float | None) -> None:
    assert silence_before_the_end(replace(end, rules=()), text, probability) == end.settle
