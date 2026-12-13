import threading
from dataclasses import dataclass, field

import anyio
import pytest
from aican_audio_source.audio import Address, AudioAmbiguous, Track, Tracks
from aican_audio_source.audio import AudioRefused as SourceRefused
from aican_audio_source.ports import AudioSource
from aican_player.track import Ended
from aican_player.track import Track as PlayerTrack

from aican.configuration.settings import ListeningSettings
from aican.entrypoints.lifecycle import Draining, Switched, switched
from aican.entrypoints.speaking.background import (
    Asked,
    Sounding,
    Through,
    asked_of,
    drawn,
    reading_of,
    several,
    whole,
)
from aican.entrypoints.speaking.effects import HOLD_MUSIC, STARTUP_MUSIC
from aican.features.speaking.abilities.background.domain.reading import Mode, Reading
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.domain.audio import AudioRefused
from tests.entrypoints.conftest import SOUND, Wire

pytestmark = pytest.mark.anyio

type Found = Tracks | SourceRefused | AudioAmbiguous


def a_track(title: str) -> Track:
    address = Address(location=f"/{title}?t=hidden", shown=f"/{title}")
    return Track(title=title, artist=None, address=address, live=True, timeout=2.0)


@dataclass(frozen=True)
class Source:
    given: Tracks | SourceRefused = (a_track("a"),)

    def tracks(self) -> Tracks | SourceRefused:
        return self.given

    def find(self, asked: str, /) -> Found:
        return AudioAmbiguous(names=(asked, f"{asked} too"))


class Opening:
    def __init__(self, source: AudioSource | None) -> None:
        self._source: AudioSource | None = source

    async def __aenter__(self) -> AudioSource | None:
        await anyio.lowlevel.checkpoint()
        return self._source

    async def __aexit__(self, *_: object) -> None:
        await anyio.lowlevel.checkpoint()


def opened(source: AudioSource | None) -> Opening:
    return Opening(source)


DRAINING = Draining(port="hold_music", after=0.0)


async def asked(source: Source | None) -> Found:
    async with switched(opened(source), DRAINING) as switch:
        return await asked_of(switch, whole)


async def test_a_source_gives_its_tracks() -> None:
    assert await asked(Source()) == (a_track("a"),)


async def test_no_source_is_refused() -> None:
    assert await asked(None) == SourceRefused(reason="no audio source is set")


async def test_a_source_replaced_while_it_is_asked_is_refused() -> None:
    async with switched(opened(Source()), DRAINING) as switch:
        found: list[Found] = []
        started, answering = anyio.Event(), threading.Event()

        async def asking() -> None:
            found.append(await asked_of(switch, lambda _: (late(started, answering),)))

        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(asking)
            await started.wait()
            await switch.switch(opened(None))
            await anyio.wait_all_tasks_blocked()
            answering.set()
        assert found == [SourceRefused(reason="the audio source was replaced")]


def late(started: anyio.Event, answering: threading.Event) -> Track:
    anyio.from_thread.run_sync(started.set)
    _ = answering.wait(timeout=5)
    return a_track("late")


async def tracks_of(switch: Switched[AudioSource | None], ask: str | None) -> Tracks | AudioRefused:
    return await Asked(switch=switch, ask=whole if ask is None else lambda source: source.find(ask)).tracks()


async def test_the_tracks_asked_are_those_of_the_source() -> None:
    async with switched(opened(Source()), DRAINING) as switch:
        assert await tracks_of(switch, None) == (a_track("a"),)


async def test_a_refusal_of_the_source_is_one_of_the_background() -> None:
    async with switched(opened(Source(SourceRefused(reason="down"))), DRAINING) as switch:
        assert await tracks_of(switch, None) == AudioRefused(reason="down")


async def test_a_name_that_became_ambiguous_is_refused() -> None:
    async with switched(opened(Source()), DRAINING) as switch:
        assert await tracks_of(switch, "jazz") == AudioRefused(reason=several(("jazz", "jazz too")))


@dataclass
class Deck:
    told: list[object] = field(default_factory=list[object])

    async def play(self, track: PlayerTrack, /, *, rising: bool, resumed: bool) -> Ended:
        await anyio.lowlevel.checkpoint()
        self.told.append((track, rising, resumed))
        return Ended(heard=True, reason=None)

    async def pause(self) -> None:
        await anyio.lowlevel.checkpoint()
        self.told.append("pause")

    async def resume(self) -> None:
        await anyio.lowlevel.checkpoint()
        self.told.append("resume")


async def test_the_player_is_given_the_address_of_the_track() -> None:
    deck = Deck()
    through = Through(player=deck)
    _ = await through.play(a_track("a"), rising=True, resumed=True)
    await through.pause()
    await through.resume()
    given = PlayerTrack(location="/a?t=hidden", shown="/a", live=True, timeout=2.0)
    assert deck.told == [(given, True, True), "pause", "resume"]


def test_every_track_is_drawn_once() -> None:
    tracks = tuple(a_track(title) for title in "abc")
    assert sorted(track.title for track in drawn(tracks)) == ["a", "b", "c"]


def test_a_listening_is_read_in_order_once_by_default() -> None:
    assert reading_of(ListeningSettings()) == Reading(mode=Mode.IN_ORDER, repeat=False)


FROM_FILE: dict[str, object] = {"adapter": "file", "file": {"path": "hold.wav"}}


async def test_the_background_holds_the_music_of_the_hold_and_of_the_start(wire: Wire) -> None:
    async with wire(hold_music={"adapter": "none", "startup": FROM_FILE}) as wired:
        assert list(wired.pipeline.audio_out.music.background.defaults) == [STARTUP_MUSIC]


async def test_the_hold_music_is_held_and_released(wire: Wire) -> None:
    async with wire(hold_music=FROM_FILE) as wired:
        music = wired.pipeline.audio_out.music
        holding = music.holding(HOLD_MUSIC)
        await holding()
        held = music.background.wanted
        holding.fade()
        assert (held, music.background.wanted) == (music.background.defaults[HOLD_MUSIC], None)


async def test_the_player_sounds_in_the_channel_of_the_hold_music_through_its_effects(wire: Wire) -> None:
    async with wire() as wired:
        audio_out = wired.pipeline.audio_out
        sounding = Sounding(outlet=audio_out.player.output(Kind.HOLD_MUSIC), effects=audio_out.effects)
        sounding.play(b"".join(sounding.treated(iter([SOUND]))))
        queued = sounding.queued()
        sounding.stop()
        assert (queued, sounding.queued()) == (len(SOUND), 0)


async def test_only_the_music_of_the_hold_resumes_its_only_track(wire: Wire) -> None:
    async with wire(hold_music={**FROM_FILE, "startup": FROM_FILE}) as wired:
        readers = wired.pipeline.audio_out.music.background.defaults
        assert {name: reader.resumes for name, reader in readers.items()} == {HOLD_MUSIC: True, STARTUP_MUSIC: False}
