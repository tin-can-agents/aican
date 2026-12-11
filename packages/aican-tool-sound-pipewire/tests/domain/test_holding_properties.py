from aican_tool_sound.entries import Entry
from aican_tool_sound_pipewire.domain.capture import Capture, properties
from aican_tool_sound_pipewire.domain.holding import holds
from hypothesis import given
from hypothesis import strategies as st


def capture(targets: dict[Entry, str]) -> Capture:
    return Capture(
        guard="setpriv", program="pw-record", sink="aican", description="Aican", targets=targets, latency="20ms"
    )


TARGETS = st.dictionaries(st.sampled_from(Entry), st.text(min_size=1))


@given(TARGETS, st.sampled_from(Entry))
def test_the_recorder_of_an_entry_holds_its_output_unless_it_has_a_target(
    targets: dict[Entry, str], entry: Entry
) -> None:
    asked = capture(targets)
    assert holds(asked, "pw-record", [properties(asked, entry)]) is (entry not in targets)
