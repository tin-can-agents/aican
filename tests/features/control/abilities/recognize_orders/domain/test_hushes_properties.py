from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.hushes import changes

CHANNEL = st.sampled_from(["programs", "alarm", "notification"])
HUSHED = st.frozensets(CHANNEL)
ALIASES = st.frozensets(st.sampled_from(["One", "Two", "Three"]), min_size=1)
DECLARED = st.dictionaries(CHANNEL, ALIASES)


@given(HUSHED, DECLARED)
def test_nothing_changes_while_the_same_channels_stay_hushed(
    hushed: frozenset[str], declared: dict[str, frozenset[str]]
) -> None:
    assert changes(hushed, hushed, declared) == ()


@given(HUSHED, HUSHED, DECLARED)
def test_each_channel_that_changes_with_tools_on_it_is_told_once(
    before: frozenset[str], now: frozenset[str], declared: dict[str, frozenset[str]]
) -> None:
    assert len(changes(before, now, declared)) == len((before ^ now) & declared.keys())
