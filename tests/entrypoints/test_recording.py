from dataclasses import dataclass
from pathlib import Path

import anyio
import pytest
from aican_kernel.bus import Bus
from aican_kernel.events import Failed

from aican.configuration.settings import RecordingSettings
from aican.entrypoints.recording import UNRECORDED, Taps, opened_recording

pytestmark = pytest.mark.anyio

TWENTY_MS = b"\x01\x00" * 960


@dataclass(frozen=True, slots=True, kw_only=True)
class Audio:
    pcm: bytes
    at: float


HEARD = Audio(pcm=TWENTY_MS, at=2.5)


def files(directory: Path, **table: object) -> RecordingSettings:
    return RecordingSettings.model_validate({"adapter": "files", "files": {"directory": str(directory), **table}})


async def recorded(directory: Path, settings: RecordingSettings) -> list[str]:
    async with opened_recording(settings, Bus(buffer=8).publish, lambda: 2.5) as taps:
        taps.heard(HEARD)
        taps.played(HEARD)
    return sorted([path.name.partition("-")[2] async for path in anyio.Path(directory).rglob("*.wav")])


async def test_what_is_heard_and_played_is_kept_once_the_recording_is_left(tmp_path: Path) -> None:
    assert await recorded(tmp_path, files(tmp_path)) == ["heard.wav", "played.wav"]


async def test_a_stream_the_adapter_does_not_ask_for_is_not_recorded(tmp_path: Path) -> None:
    assert await recorded(tmp_path, files(tmp_path, heard=False)) == ["played.wav"]


async def taps_of_none() -> Taps:
    async with opened_recording(RecordingSettings(), Bus(buffer=8).publish) as taps:
        return taps


async def test_a_recording_that_keeps_nothing_plugs_nothing_in() -> None:
    assert await taps_of_none() is UNRECORDED


async def running_tasks_while_recording(settings: RecordingSettings) -> int:
    before = len(anyio.get_running_tasks())
    async with opened_recording(settings, Bus(buffer=8).publish):
        await anyio.wait_all_tasks_blocked()
        return len(anyio.get_running_tasks()) - before


async def test_no_recording_task_runs_when_nothing_is_kept() -> None:
    assert await running_tasks_while_recording(RecordingSettings()) == 0


async def test_one_recording_task_runs_when_takes_are_kept(tmp_path: Path) -> None:
    assert await running_tasks_while_recording(files(tmp_path)) == 1


def test_audio_given_to_nothing_goes_nowhere() -> None:
    assert UNRECORDED.heard(HEARD) is None


async def failure_of_a_take_that_cannot_be_written(directory: Path) -> str:
    bus = Bus(buffer=8)
    async with bus.subscribed(Failed) as failures:
        with pytest.RaisesGroup(OSError, flatten_subgroups=True):
            async with opened_recording(files(directory), bus.publish, lambda: 2.5) as taps:
                taps.heard(HEARD)
        return failures.receive_nowait().problem.message


async def test_a_take_that_cannot_be_written_is_told_on_the_bus(tmp_path: Path) -> None:
    _ = (tmp_path / "taken").write_text("", encoding="utf-8")
    assert await failure_of_a_take_that_cannot_be_written(tmp_path / "taken") == "recording stopped while running"
