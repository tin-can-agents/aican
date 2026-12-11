from aican_tool_launch.targets import Refused
from aican_tool_launch_gio.domain.entry import DesktopEntry, targets_of
from hypothesis import given
from hypothesis import strategies as st

ENTRIES = st.builds(DesktopEntry, path=st.text(), limit=st.none() | st.integers(min_value=0, max_value=1))
TARGETS = st.lists(st.sampled_from(["/a.ogg", "https://example.org/b.ogg", "--sout", "song.ogg"]), max_size=3)


@given(ENTRIES, TARGETS)
def test_an_application_is_never_given_more_targets_than_it_takes(entry: DesktopEntry, targets: list[str]) -> None:
    taken = targets_of(entry, {"targets": targets})
    assert isinstance(taken, Refused) or entry.limit is None or len(taken) <= entry.limit


@given(ENTRIES, TARGETS)
def test_targets_are_taken_all_or_not_at_all(entry: DesktopEntry, targets: list[str]) -> None:
    taken = targets_of(entry, {"targets": targets})
    assert isinstance(taken, Refused) or taken == tuple(targets)
