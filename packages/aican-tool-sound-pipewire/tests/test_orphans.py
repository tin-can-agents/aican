import json
import os
from pathlib import Path
from typing import cast

import anyio
import pytest
from aican_tool_sound_pipewire.orphans import ended, holds, orphans
from aican_tool_sound_pipewire.settings import PipeWireSettings
from anyio.abc import ByteReceiveStream, Process

pytestmark = pytest.mark.anyio

PATIENCE = 5.0
POLL = 0.001
SETTINGS = PipeWireSettings()
SINK = json.dumps({"media.class": "Audio/Sink", "node.name": "aican.programs"})
ALARM = json.dumps({"media.class": "Audio/Sink", "node.name": "aican.alarm"})
TARGETED = PipeWireSettings.model_validate({"targets": {"alarm": "alsa_output.usb"}})
OTHER = json.dumps({"media.class": "Audio/Sink", "node.name": "another"})


def listed(proc: Path, pid: int, *arguments: str) -> None:
    (proc / str(pid)).mkdir()
    _ = (proc / str(pid) / "cmdline").write_bytes(b"\0".join(argument.encode() for argument in arguments) + b"\0")


def test_a_recorder_that_creates_the_output_of_the_bridge_holds_it() -> None:
    assert holds(["/usr/bin/pw-record", "--rate", "48000", "-P", SINK, "-"], SETTINGS)


def test_a_recorder_that_creates_the_output_of_any_entry_holds_it() -> None:
    assert holds(["pw-record", "-P", ALARM, "-"], SETTINGS)


def test_a_recorder_of_an_output_the_bridge_takes_from_elsewhere_holds_nothing_of_the_bridge() -> None:
    assert not holds(["pw-record", "-P", ALARM, "-"], TARGETED)


def test_a_recorder_that_creates_another_output_holds_nothing_of_the_bridge() -> None:
    assert not holds(["pw-record", "-P", OTHER, "-"], SETTINGS)


def test_a_program_of_another_name_holds_nothing_of_the_bridge() -> None:
    assert not holds(["pw-play", "-P", SINK, "-"], SETTINGS)


def test_a_recorder_that_takes_what_an_output_plays_holds_nothing() -> None:
    assert not holds(["pw-record", "-P", json.dumps({"stream.capture.sink": True}), "-"], SETTINGS)


def test_an_argument_that_is_not_json_is_ignored() -> None:
    assert not holds(["pw-record", "--rate", "48000", "[1, 2", "{}", "-"], SETTINGS)


def test_a_node_name_that_is_not_a_text_holds_nothing() -> None:
    assert not holds(["pw-record", "-P", json.dumps({"media.class": "Audio/Sink", "node.name": [1]}), "-"], SETTINGS)


def test_a_process_with_no_arguments_holds_nothing() -> None:
    assert not holds([], SETTINGS)


def test_a_properties_argument_that_is_not_an_object_is_ignored() -> None:
    assert not holds(["pw-record", "[1]"], SETTINGS)


async def test_the_orphans_are_the_recorders_of_the_user_that_hold_the_output(tmp_path: Path) -> None:
    listed(tmp_path, 10, "pw-record", "-P", SINK, "-")
    listed(tmp_path, 11, "pw-record", "-P", OTHER, "-")
    listed(tmp_path, 12, "bash")
    (tmp_path / "self").mkdir()
    assert await orphans(anyio.Path(tmp_path), SETTINGS, os.getuid()) == [10]


async def test_a_recorder_of_another_user_is_not_an_orphan_of_the_bridge(tmp_path: Path) -> None:
    listed(tmp_path, 10, "pw-record", "-P", SINK, "-")
    assert await orphans(anyio.Path(tmp_path), SETTINGS, os.getuid() + 1) == []


async def test_a_process_that_left_while_the_list_was_read_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "10").mkdir()
    assert await orphans(anyio.Path(tmp_path), SETTINGS, os.getuid()) == []


async def ended_and_reaped(process: Process, *, grace: float) -> None:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(process.wait)
        await ended(process.pid, grace=grace, poll=POLL)


async def test_a_process_is_asked_to_end_and_gone() -> None:
    process = await anyio.open_process(["sleep", "60"])
    async with process:
        await ended_and_reaped(process, grace=1.0)
    assert process.returncode is not None


async def deaf_to_the_request(process: Process) -> None:
    with anyio.fail_after(PATIENCE):
        _ = await cast("ByteReceiveStream", process.stdout).receive()


async def test_a_process_that_ignores_the_request_is_killed() -> None:
    script = "trap '' TERM; echo deaf; while true; do sleep 0.05; done"
    process = await anyio.open_process(["sh", "-c", script])
    async with process:
        await deaf_to_the_request(process)
        await ended_and_reaped(process, grace=0.01)
    assert process.returncode is not None


async def test_ending_a_process_that_is_already_gone_is_harmless() -> None:
    process = await anyio.open_process(["true"])
    async with process:
        _ = await process.wait()
    await ended(process.pid, grace=0.1, poll=POLL)
