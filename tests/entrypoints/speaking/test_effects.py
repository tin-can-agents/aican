from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from itertools import chain

import pytest
from aican_kernel.events import Event

from aican.configuration.settings import ChannelsSettings
from aican.entrypoints.speaking import effects
from aican.entrypoints.speaking.effects import (
    CHANNELS,
    CLIP,
    HOLD_MUSIC,
    STARTUP_MUSIC,
    ChannelEffects,
    EffectedRecordings,
    EffectedSound,
    effected_frames,
    entered_effects,
)
from aican.features.conversation.abilities.hold_conversation.domain.ports import Recordings

pytestmark = pytest.mark.anyio

SOUND = b"\x10\x00" * 480
FASTER: dict[str, object] = {"effects": {"ffmpeg": {"chain": [{"effect": "speed", "factor": 2.0}]}}}


async def unpublished(_event: Event, /) -> None:
    return None


def channels(**sections: dict[str, object]) -> ChannelsSettings:
    return ChannelsSettings.model_validate(sections)


@asynccontextmanager
async def entered(settings: ChannelsSettings) -> AsyncGenerator[ChannelEffects]:
    async with AsyncExitStack() as adapters:
        yield await entered_effects(adapters, settings, drain_after=1.0, publish=unpublished)


def names(opened: ChannelEffects) -> dict[str, str]:
    return {producer: switch.current.fingerprint for producer, switch in opened.switches.items()}


async def test_every_channel_lets_its_sound_through_as_it_is_by_default() -> None:
    async with entered(channels()) as opened:
        assert names(opened) == dict.fromkeys(CHANNELS, "")


async def test_the_effects_of_a_channel_are_those_of_its_section_alone() -> None:
    async with entered(channels(clip=FASTER)) as opened:
        assert names(opened) == {**dict.fromkeys(CHANNELS, ""), CLIP: "atempo=2.0"}


async def test_the_startup_music_goes_through_the_effects_of_the_hold_music() -> None:
    async with entered(channels(hold_music=FASTER)) as opened:
        assert (names(opened)[HOLD_MUSIC], names(opened)[STARTUP_MUSIC]) == ("atempo=2.0", "atempo=2.0")


async def test_a_reload_opens_the_effects_that_changed() -> None:
    async with entered(channels()) as opened:
        assert await opened.reload(channels(), channels(clip=FASTER))
        assert names(opened)[CLIP] == "atempo=2.0"


async def test_a_reload_keeps_the_effects_that_did_not_change() -> None:
    async with entered(channels(clip=FASTER)) as opened:
        kept = opened.switches[CLIP].current
        assert await opened.reload(channels(clip=FASTER), channels(clip={**FASTER, "gain": 0.5}))
        assert opened.switches[CLIP].current is kept


async def test_effects_that_cannot_be_opened_at_a_reload_leave_the_running_ones() -> None:
    async with entered(channels()) as opened:
        refused = channels(clip={"effects": {"adapter": "no-such-effect"}})
        assert (await opened.reload(channels(), refused), names(opened)[CLIP]) == (False, "")


async def test_a_sound_under_way_takes_the_effects_reloaded_from_there() -> None:
    async with entered(channels()) as opened:
        effect = opened.started(CLIP)
        before = effect.push(SOUND)
        _ = await opened.reload(channels(), channels(clip=FASTER))
        after = effect.push(SOUND * 100) + effect.end()
        assert (before, len(after) < len(SOUND * 60)) == (SOUND, True)


@dataclass
class Tailed:
    def push(self, pcm: bytes, /) -> bytes:
        return pcm.upper()

    def end(self) -> bytes:
        return b"tail"


@dataclass
class Swallowing:
    held: list[bytes] = field(default_factory=list[bytes])

    def push(self, pcm: bytes, /) -> bytes:
        self.held.append(pcm)
        return b""

    def end(self) -> bytes:
        return b""


@dataclass
class Ear:
    heard: list[bytes] = field(default_factory=list[bytes])

    async def __call__(self, pcm: bytes, /) -> None:
        self.heard.append(pcm)


async def played_whole(_path: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool:
    await hear(b"clip")
    return True


async def cut_short(_path: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool:
    await hear(b"clip")
    return False


async def test_a_clip_goes_through_its_effects_to_its_end() -> None:
    ear = Ear()
    _ = await EffectedRecordings(recordings=played_whole, started=Tailed)("/a", ear)
    assert ear.heard == [b"CLIP", b"tail"]


async def test_a_clip_held_back_by_its_effects_is_not_heard_empty() -> None:
    ear = Ear()
    _ = await EffectedRecordings(recordings=played_whole, started=Swallowing)("/a", ear)
    assert ear.heard == []


@pytest.mark.parametrize("recordings", [played_whole, cut_short])
async def test_a_clip_says_whether_it_was_played_whole(
    recordings: Recordings,
) -> None:
    effected = EffectedRecordings(recordings=recordings, started=Tailed)
    assert await effected("/a", Ear()) is await recordings("/a", Ear())


class Program:
    async def heard(self) -> AsyncGenerator[bytes]:
        yield b"one"
        yield b"two"


async def test_the_sound_of_a_program_goes_through_its_effects() -> None:
    heard = EffectedSound(sound=Program(), started=Tailed).heard()
    assert [pcm async for pcm in heard] == [b"ONE", b"TWO", b"tail"]


def test_a_music_goes_through_its_effects_to_its_end() -> None:
    assert list(effected_frames(iter((b"one", b"two")), Tailed)) == [b"ONE", b"TWO", b"tail"]


def test_what_is_not_sound_goes_past_the_effects_as_it_is() -> None:
    assert list(effected_frames(chain((b"one",), ("unreadable",)), Tailed)) == [b"ONE", "unreadable", b"tail"]


def test_the_effects_have_a_producer_for_every_channel_but_the_voice() -> None:
    assert set(effects.CHANNELS.values()) == set(ChannelsSettings.model_fields) - {"voice"}
