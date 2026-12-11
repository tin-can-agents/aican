import pytest
from aican_tool_sound.entries import Entry
from aican_tool_sound_pipewire.domain.capture import Capture
from aican_tool_sound_pipewire.domain.holding import holds


def capture(targets: dict[Entry, str]) -> Capture:
    return Capture(
        guard="setpriv",
        program="pw-record",
        sink="aican",
        description="Aican",
        targets=targets,
        latency="20ms",
    )


OWN = capture({})
TARGETED = capture({Entry.ALARM: "alsa_output.usb"})
PROGRAMS: dict[str, object] = {"media.class": "Audio/Sink", "node.name": "aican.programs"}
ALARM: dict[str, object] = {"media.class": "Audio/Sink", "node.name": "aican.alarm"}


@pytest.mark.parametrize("program", ["pw-record", "/usr/bin/pw-record"])
def test_a_recorder_that_creates_the_output_of_the_bridge_holds_it(program: str) -> None:
    assert holds(OWN, program, [{}, PROGRAMS])


def test_a_recorder_that_creates_the_output_of_any_entry_holds_it() -> None:
    assert holds(OWN, "pw-record", [ALARM])


def test_a_recorder_of_an_output_the_bridge_takes_from_elsewhere_holds_nothing_of_the_bridge() -> None:
    assert not holds(TARGETED, "pw-record", [ALARM])


@pytest.mark.parametrize("program", ["pw-play", "", "/pw-record/pw-play"])
def test_a_program_of_another_name_holds_nothing_of_the_bridge(program: str) -> None:
    assert not holds(OWN, program, [PROGRAMS])


@pytest.mark.parametrize(
    "properties",
    [
        {},
        {"media.class": "Audio/Sink"},
        {"node.name": "aican.programs"},
        {"media.class": "Audio/Sink", "node.name": "another"},
        {"media.class": "Audio/Source", "node.name": "aican.programs"},
        {"media.class": "Audio/Sink", "node.name": ["aican.programs"]},
        {"stream.capture.sink": True},
    ],
)
def test_a_recorder_that_creates_no_output_of_the_bridge_holds_nothing_of_it(properties: dict[str, object]) -> None:
    assert not holds(OWN, "pw-record", [properties])
