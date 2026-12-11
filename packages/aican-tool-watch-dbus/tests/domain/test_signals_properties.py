from typing import Final

from aican_tool_watch_dbus.domain.signals import Followed, followed_members
from hypothesis import given
from hypothesis import strategies as st

NAMES: Final = st.sampled_from(["a", "b", "c"])
FOLLOWED: Final = st.lists(st.builds(Followed, NAMES, NAMES))


@given(FOLLOWED, NAMES, st.sets(NAMES))
def test_a_member_is_told_when_it_is_followed_and_changed(
    followed: list[Followed], interface: str, changed: set[str]
) -> None:
    expected = {each.member for each in followed if each.interface == interface} & changed
    assert set(followed_members(followed, interface, changed)) == expected


@given(FOLLOWED, NAMES, st.sets(NAMES))
def test_no_member_is_told_twice(followed: list[Followed], interface: str, changed: set[str]) -> None:
    told = followed_members(followed, interface, changed)
    assert len(told) == len(set(told))
