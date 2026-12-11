from functools import reduce
from typing import Final

from aican_tool_watch_dbus.domain.watch import ACTIVITIES, AllFollowed, Watched, gone, owned, signalled, tool_named
from hypothesis import given
from hypothesis import strategies as st

PATH: Final = "/org/mpris/MediaPlayer2"
TOOLS: Final = tuple(
    Watched(alias=alias, destination=f"org.mpris.MediaPlayer2.{alias}", path=PATH, activity=ACTIVITIES[0])
    for alias in ("one", "two")
)
NAMES = st.sampled_from(["org.mpris.MediaPlayer2.one", "org.mpris.MediaPlayer2.two.instance7"])
OWNERS = st.sampled_from([":1.1", ":1.2"])
CHANGES = st.lists(st.tuples(NAMES, OWNERS | st.just("")))


def changed(followed: AllFollowed, change: tuple[str, str]) -> AllFollowed:
    name, owner = change
    tool = tool_named(TOOLS, name) or TOOLS[0]
    return owned(followed, tool, name, owner) if owner else gone(followed, name)


def after(changes: list[tuple[str, str]]) -> AllFollowed:
    return reduce(changed, changes, ())


@given(CHANGES)
def test_a_name_is_followed_once_at_most(changes: list[tuple[str, str]]) -> None:
    names = [each.name for each in after(changes)]
    assert len(set(names)) == len(names)


@given(CHANGES, NAMES)
def test_a_name_that_leaves_is_no_longer_followed(changes: list[tuple[str, str]], name: str) -> None:
    assert name not in {each.name for each in gone(after(changes), name)}


@given(CHANGES, OWNERS)
def test_a_signal_concerns_only_names_of_its_owner(changes: list[tuple[str, str]], owner: str) -> None:
    found = signalled(after(changes), owner, PATH, ACTIVITIES[0].interface)
    assert {each.owner for each in found} <= {owner}
