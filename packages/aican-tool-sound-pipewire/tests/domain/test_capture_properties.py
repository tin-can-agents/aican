from typing import Final

from aican_tool_sound.entries import Entry
from aican_tool_sound_pipewire.domain.capture import Capture, command, created, recorder, source_of
from hypothesis import given
from hypothesis import strategies as st

ENTRIES: Final = st.sampled_from(Entry)
NAMES: Final = st.text(min_size=1)
CAPTURES: Final = st.builds(
    Capture,
    guard=NAMES,
    program=NAMES,
    sink=NAMES,
    description=NAMES,
    targets=st.dictionaries(ENTRIES, NAMES),
    latency=NAMES,
)


@given(CAPTURES)
def test_an_output_is_created_for_each_entry_without_a_target(capture: Capture) -> None:
    assert len(created(capture)) == len(Entry) - len(capture.targets)


@given(CAPTURES, ENTRIES)
def test_an_entry_is_captured_from_its_target_or_from_an_output_created(capture: Capture, entry: Entry) -> None:
    assert source_of(capture, entry) in {*capture.targets.values(), *created(capture)}


@given(CAPTURES, ENTRIES)
def test_the_recorder_always_runs_under_its_guard(capture: Capture, entry: Entry) -> None:
    assert command(capture, entry)[0] == capture.guard


@given(CAPTURES, ENTRIES)
def test_the_recorder_always_writes_to_its_standard_output(capture: Capture, entry: Entry) -> None:
    assert recorder(capture, entry)[-1] == "-"
