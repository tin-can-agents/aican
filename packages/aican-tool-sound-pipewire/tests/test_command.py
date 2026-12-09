import json
from typing import cast

from aican_tool_sound.entries import Entry
from aican_tool_sound_pipewire.command import command, created, properties, recorder, sink_of
from aican_tool_sound_pipewire.settings import PipeWireSettings

OWN = PipeWireSettings(description="Aican")
TARGETED = PipeWireSettings.model_validate({"description": "Aican", "targets": {"programs": "alsa_output.usb"}})


def of(settings: PipeWireSettings, entry: Entry) -> object:
    arguments = recorder(settings, entry)
    return cast("object", json.loads(arguments[arguments.index("-P") + 1]))


def test_the_recorder_records_mono_samples_of_16_bits_at_48_khz() -> None:
    assert recorder(OWN, Entry.PROGRAMS)[:9] == (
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
    assert recorder(OWN, Entry.PROGRAMS)[-1] == "-"


def test_each_entry_has_an_output_named_after_it() -> None:
    assert [sink_of(OWN, entry) for entry in Entry] == ["aican.programs", "aican.alarm", "aican.notification"]


def test_without_a_target_the_recorder_is_an_output_of_its_own() -> None:
    assert of(OWN, Entry.ALARM) == {
        "media.class": "Audio/Sink",
        "node.name": "aican.alarm",
        "node.description": "Aican alarm",
        "priority.session": 1,
        "priority.driver": 1,
    }


def test_with_a_target_the_recorder_listens_to_that_output() -> None:
    arguments = recorder(TARGETED, Entry.PROGRAMS)
    assert arguments[arguments.index("--target") + 1] == "alsa_output.usb"


def test_with_a_target_the_recorder_takes_what_the_output_plays() -> None:
    assert properties(TARGETED, Entry.PROGRAMS) == {"stream.capture.sink": True, "node.description": "Aican programs"}


def test_a_target_given_for_one_entry_leaves_the_others_created() -> None:
    assert "--target" not in recorder(TARGETED, Entry.NOTIFICATION)


def test_the_outputs_created_are_those_of_the_entries_without_a_target() -> None:
    assert created(TARGETED) == frozenset({"aican.alarm", "aican.notification"})


def test_the_recorder_dies_with_the_bridge() -> None:
    assert command(OWN, Entry.PROGRAMS)[:4] == ("setpriv", "--pdeathsig", "SIGKILL", "pw-record")


def test_the_command_runs_the_recorder_after_its_guard() -> None:
    assert command(OWN, Entry.ALARM)[3:] == recorder(OWN, Entry.ALARM)
