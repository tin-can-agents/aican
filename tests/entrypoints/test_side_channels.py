from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from aican_kernel.bus import Bus
from aican_telemetry_sink import reports
from aican_telemetry_sink.ports import Telemetry
from aican_transport.received import Frame, Speaker

from aican.configuration.settings import Settings
from aican.entrypoints.lifecycle import switched
from aican.entrypoints.recording import UNRECORDED, Taps
from aican.entrypoints.side_channels import (
    Recorded,
    Reporting,
    RunTold,
    rebuilt_recording,
    rebuilt_telemetry,
    stalls_told,
)
from aican.features.conversation.domain.turn_trace import AudioStalled, Counted
from aican.features.recording.abilities.record.domain.ports import Audio
from aican.features.speaking.abilities.mix.domain.played import Played
from tests.entrypoints.conftest import DRAINING, Reports, SettingsOf, Wire

pytestmark = pytest.mark.anyio

FRAME = Frame(pcm=b"\x01\x00", at=1.0, position=0, speaker=Speaker(id="me", name="Me"))
PLAYED = Played(pcm=b"\x02\x00", at=2.0)
TOLD = RunTold(hearing={}, speech={}, assistant={})


@dataclass(slots=True)
class Tapped:
    heard: list[Audio] = field(default_factory=list[Audio])
    played: list[Audio] = field(default_factory=list[Audio])
    passed: list[Frame] = field(default_factory=list[Frame])

    async def passing(self, frame: Frame) -> None:
        self.passed.append(frame)


async def recorded() -> Tapped:
    tapped = Tapped()
    taps = Taps(heard=tapped.heard.append, played=tapped.played.append)
    async with switched(nullcontext(taps), DRAINING) as switch:
        recording = Recorded(switch=switch)
        await recording.heard(tapped.passing)(FRAME)
        recording.played(PLAYED)
    return tapped


async def test_a_frame_heard_is_recorded_and_passed_on() -> None:
    tapped = await recorded()
    assert (tapped.heard, tapped.passed) == ([FRAME], [FRAME])


async def test_the_sound_played_is_recorded() -> None:
    assert (await recorded()).played == [PLAYED]


async def test_nothing_is_recorded_while_the_recording_is_suspended() -> None:
    tapped = Tapped()
    taps = Taps(heard=tapped.heard.append, played=tapped.played.append)
    async with switched(nullcontext(taps), DRAINING) as switch:
        recording = Recorded(switch=switch)
        recording.suspended = True
        await recording.heard(tapped.passing)(FRAME)
        recording.played(PLAYED)
    assert (tapped.heard, tapped.played, tapped.passed) == ([], [], [FRAME])


async def test_a_report_reaches_the_telemetry_in_place_in_its_own_words(wire: Wire) -> None:
    async with wire() as wired:
        wired.tunable.kit.sides.telemetry(Counted(name="interruption"))
    assert wired.reports.kept == [reports.Counted(name="interruption")]


def test_a_stall_of_the_audio_is_told_to_the_telemetry() -> None:
    told: list[object] = []
    stalls_told(told.append)(0.5)
    assert told == [AudioStalled(waited=0.5)]


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloaded:
    settings: Settings
    kept: bool


def telling(port: Telemetry) -> AbstractAsyncContextManager[Telemetry]:
    return nullcontext(port)


async def telemetry_reloaded(running: Settings, loaded: Settings, said: RunTold = TOLD) -> Reloaded:
    first = Reports()
    async with switched(telling(first), DRAINING) as switch:
        taken = await rebuilt_telemetry(Reporting(switch=switch), (running, TOLD), (loaded, said), Bus(buffer=8))
        return Reloaded(settings=taken, kept=switch.current is first)


def to_files(directory: Path) -> dict[str, object]:
    return {"opentelemetry": {"directory": str(directory)}}


async def test_the_telemetry_is_left_alone_when_neither_its_section_nor_the_run_changed(
    settings_of: SettingsOf,
) -> None:
    running = settings_of()
    assert await telemetry_reloaded(running, running) == Reloaded(settings=running, kept=True)


async def test_the_telemetry_is_rebuilt_when_the_run_is_told_otherwise(
    settings_of: SettingsOf, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    running = settings_of(telemetry=to_files(tmp_path))
    reloaded = await telemetry_reloaded(running, running, replace(TOLD, speech={"aican.speech.voice": "other"}))
    assert reloaded == Reloaded(settings=running, kept=False)


async def test_a_telemetry_that_cannot_start_leaves_the_running_one(settings_of: SettingsOf) -> None:
    running = settings_of()
    loaded = settings_of(telemetry={"adapter": "no-such-sink"}, hang_after=99.0)
    reloaded = await telemetry_reloaded(running, loaded)
    assert (reloaded.settings.telemetry, reloaded.settings.hang_after, reloaded.kept) == (
        running.telemetry,
        99.0,
        True,
    )


async def recording_reloaded(running: Settings, loaded: Settings) -> Reloaded:
    async with switched(nullcontext(UNRECORDED), DRAINING) as switch:
        taken = await rebuilt_recording(Recorded(switch=switch), running, loaded, Bus(buffer=8))
        return Reloaded(settings=taken, kept=switch.current is UNRECORDED)


async def test_the_recording_is_left_alone_when_its_section_did_not_change(settings_of: SettingsOf) -> None:
    running = settings_of()
    assert await recording_reloaded(running, running) == Reloaded(settings=running, kept=True)


async def test_the_recording_is_rebuilt_when_its_section_changed(settings_of: SettingsOf, tmp_path: Path) -> None:
    loaded = settings_of(recording={"adapter": "files", "files": {"directory": str(tmp_path)}})
    assert await recording_reloaded(settings_of(), loaded) == Reloaded(settings=loaded, kept=False)


async def test_a_recording_that_cannot_start_leaves_the_running_one(settings_of: SettingsOf) -> None:
    running = settings_of()
    loaded = settings_of(recording={"adapter": "no-such-recording"})
    assert await recording_reloaded(running, loaded) == Reloaded(settings=running, kept=True)
