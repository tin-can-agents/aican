import json
from typing import cast

from aican_tool_sound_pipewire.command import command, properties, recorder
from aican_tool_sound_pipewire.settings import PipeWireSettings

OWN = PipeWireSettings(description="Aican")
TARGETED = PipeWireSettings(description="Aican", target="alsa_output.usb")


def of(settings: PipeWireSettings) -> object:
    arguments = recorder(settings)
    return cast("object", json.loads(arguments[arguments.index("-P") + 1]))


def test_the_recorder_records_mono_samples_of_16_bits_at_48_khz() -> None:
    assert recorder(OWN)[:9] == (
        "pw-record",
        "--rate",
        "48000",
        "--channels",
        "1",
        "--format",
        "s16",
        "--latency",
        "20ms",
    )


def test_the_recorder_writes_to_its_standard_output() -> None:
    assert recorder(OWN)[-1] == "-"


def test_without_a_target_the_recorder_is_an_output_of_its_own() -> None:
    assert of(OWN) == {
        "media.class": "Audio/Sink",
        "node.name": "aican",
        "node.description": "Aican",
        "priority.session": 1,
        "priority.driver": 1,
    }


def test_with_a_target_the_recorder_listens_to_that_output() -> None:
    arguments = recorder(TARGETED)
    assert arguments[arguments.index("--target") + 1] == "alsa_output.usb"


def test_with_a_target_the_recorder_takes_what_the_output_plays() -> None:
    assert properties(TARGETED) == {"stream.capture.sink": True, "node.description": "Aican"}


def test_the_recorder_dies_with_the_bridge() -> None:
    assert command(OWN)[:4] == ("setpriv", "--pdeathsig", "SIGKILL", "pw-record")


def test_the_command_runs_the_recorder_after_its_guard() -> None:
    assert command(OWN)[3:] == recorder(OWN)
