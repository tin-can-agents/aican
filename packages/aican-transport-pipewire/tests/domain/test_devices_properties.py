import re

from aican_transport_pipewire.domain.devices import Change, change, pattern
from hypothesis import given
from hypothesis import strategies as st

KNOWN = st.dictionaries(st.sampled_from(["capture", "playback"]), st.booleans())
NAMES = st.text(alphabet=st.characters(exclude_categories=["Cc", "Cs"]), min_size=1)


@given(NAMES)
def test_a_node_is_found_by_its_own_name_whatever_its_signs(name: str) -> None:
    assert re.match(pattern(name), f"{name}:playback_1")


@given(KNOWN, st.sampled_from(["capture", "playback"]))
def test_a_device_found_is_never_lost(known: dict[str, bool], direction: str) -> None:
    assert change(known, direction, found=True) is not Change.LOST


@given(KNOWN, st.sampled_from(["capture", "playback"]))
def test_a_device_missing_never_makes_them_all_found(known: dict[str, bool], direction: str) -> None:
    assert change(known, direction, found=False) is not Change.ALL_FOUND
