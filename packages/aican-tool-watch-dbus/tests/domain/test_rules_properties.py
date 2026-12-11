from typing import Final

from aican_tool_watch_dbus.domain.rules import match_rules
from hypothesis import given
from hypothesis import strategies as st

NAMES: Final = st.lists(st.from_regex(r"[a-z]+(\.[a-z]+)+", fullmatch=True))


@given(NAMES, NAMES)
def test_there_is_one_rule_per_destination_and_per_interface(destinations: list[str], interfaces: list[str]) -> None:
    assert len(match_rules(destinations, interfaces)) == len(destinations) + len(set(interfaces))


@given(NAMES)
def test_the_properties_of_no_interface_are_followed_twice(interfaces: list[str]) -> None:
    assert len(set(match_rules((), interfaces))) == len(match_rules((), interfaces))
