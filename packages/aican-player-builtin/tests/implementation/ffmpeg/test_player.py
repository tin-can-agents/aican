import threading
from array import array
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field

import anyio
import pytest
from aican_player.track import Ended, Fades, Track
from aican_player_builtin.implementation.ffmpeg.decoding import Broken
from aican_player_builtin.implementation.ffmpeg.player import FfmpegPlayer

pytestmark = pytest.mark.anyio

SONG = Track(location="/song.mp3", shown="/song.mp3", live=False, timeout=None)
RADIO = Track(location="https://radio", shown="radio", live=True, timeout=1.0)
RATE = 2
WHOLE = Ended(heard=True, reason=None)


def pcm(*samples: int) -> bytes:
    return array("h", samples).tobytes()


def samples_of(sound: bytes) -> list[int]:
    return array("h", sound).tolist()


@dataclass
class Output:
    held: list[int] = field(default_factory=list[int])
    queue: int = 0
    heard: list[str | list[int]] = field(default_factory=list[str | list[int]])

    def play(self, pcm: bytes, /) -> None:
        self.heard.append(samples_of(pcm))

    def stop(self) -> None:
        self.heard.append("stop")

    def queued(self) -> int:
        return self.held.pop(0) if self.held else self.queue

    def treated[U](self, frames: Iterator[bytes | U], /) -> Iterator[bytes | U]:
        return frames


@dataclass
class Clock:
    at: dict[int, Callable[[], Awaitable[object]]] = field(default_factory=dict[int, Callable[[], Awaitable[object]]])
    slept: list[float] = field(default_factory=list[float])

    async def __call__(self, seconds: float) -> None:
        await anyio.lowlevel.checkpoint()
        self.slept.append(seconds)
        if len(self.slept) in self.at:
            _ = await self.at[len(self.slept)]()


@dataclass
class Decoder:
    tracks: list[tuple[bytes | Broken, ...]]
    asked: list[str] = field(default_factory=list[str])

    def __call__(self, track: Track, _start: float, /) -> Iterator[bytes | Broken]:
        self.asked.append(track.shown)
        return iter(self.tracks.pop(0))


def player(
    output: Output, *frames: bytes | Broken, clock: Clock | None = None, rise: float = 0.0, fall: float = 0.0
) -> FfmpegPlayer:
    return FfmpegPlayer(
        output=output,
        fades=lambda: Fades(rise=rise, fall=fall),
        decode=Decoder([frames, frames]),
        sleep=clock or Clock(),
        rate=RATE,
        chunk=0.5,
    )


async def test_a_track_is_played_whole_by_chunks() -> None:
    output = Output()
    _ = await player(output, pcm(1, 2), pcm(3)).play(SONG, rising=False, resumed=False)
    assert output.heard == [[1], [2], [3]]


async def test_a_track_played_whole_was_heard() -> None:
    assert await player(Output(), pcm(1)).play(SONG, rising=False, resumed=False) == WHOLE


async def test_a_track_without_sound_was_not_heard() -> None:
    assert await player(Output(), b"").play(SONG, rising=False, resumed=False) == Ended(heard=False, reason=None)


async def test_a_track_that_fails_before_any_sound_was_not_heard_and_says_why() -> None:
    ended = await player(Output(), Broken(reason="no such file")).play(SONG, rising=True, resumed=False)
    assert ended == Ended(heard=False, reason="no such file")


async def test_a_track_cut_after_its_sound_was_heard_and_says_why() -> None:
    ended = await player(Output(), pcm(1), Broken(reason="cut")).play(SONG, rising=False, resumed=False)
    assert ended == Ended(heard=True, reason="cut")


async def test_a_chunk_of_time_passes_between_chunks_but_the_first_two() -> None:
    clock = Clock()
    _ = await player(Output(), pcm(1, 2, 3), clock=clock).play(SONG, rising=False, resumed=False)
    assert clock.slept == [0.5, 0.5]


async def test_a_track_waits_while_what_it_played_is_held_back() -> None:
    clock = Clock()
    _ = await player(Output(held=[5, 5, 4]), pcm(1, 2), clock=clock).play(SONG, rising=False, resumed=False)
    assert clock.slept == [0.5, 0.5, 0.5]


async def test_a_live_track_held_back_drops_what_it_cannot_play() -> None:
    output = Output(held=[5])
    _ = await player(output, pcm(1, 2, 3, 4)).play(RADIO, rising=False, resumed=False)
    assert output.heard == [[1], [2], [4]]


LOUD = pcm(*[16384] * 8)


async def test_a_track_rises_when_asked() -> None:
    output = Output()
    _ = await player(output, LOUD, rise=2.0).play(SONG, rising=True, resumed=False)
    assert output.heard[0] == [0, 5461, 10922, 16384]


async def test_a_track_that_follows_another_does_not_rise() -> None:
    output = Output()
    _ = await player(output, LOUD, rise=2.0).play(SONG, rising=False, resumed=False)
    assert output.heard[0] == [16384]


async def cut_after(sleeps: int, output: Output, *frames: bytes, fall: float) -> None:
    with anyio.CancelScope() as scope:

        async def cut() -> None:
            scope.cancel()
            await anyio.lowlevel.checkpoint()

        _ = await player(output, *frames, clock=Clock(at={sleeps: cut}), fall=fall).play(
            SONG, rising=False, resumed=False
        )


async def test_a_track_cut_short_drops_what_it_had_queued_and_falls_from_there() -> None:
    output = Output(held=[2])
    await cut_after(1, output, LOUD, fall=2.0)
    assert output.heard == [[16384], [16384], "stop", [16384, 10922, 5461, 0]]


async def test_a_track_cut_short_without_a_fall_plays_nothing_more() -> None:
    output = Output()
    await cut_after(1, output, LOUD, fall=0.0)
    assert output.heard[-1] == "stop"


async def polled(condition: Callable[[], bool]) -> None:
    if condition():
        return
    await anyio.sleep(0.001)
    await polled(condition)


async def paused_at(
    sleeps: int, output: Output, *frames: bytes, track: Track = SONG, fall: float = 0.0, again: bool = False
) -> FfmpegPlayer:
    clock = Clock()
    played = player(output, *frames, clock=clock, fall=fall)

    async def pausing() -> None:
        await played.pause()
        if again:
            await played.pause()
        output.heard.append("paused")

    clock.at[sleeps] = pausing
    async with anyio.create_task_group() as tasks:

        async def playing() -> None:
            _ = await played.play(track, rising=False, resumed=False)

        _ = tasks.start_soon(playing)
        with anyio.fail_after(5):
            await polled(lambda: "paused" in output.heard)
        await anyio.sleep(0.01)
        await played.resume()
    return played


async def test_a_paused_track_resumes_where_it_was() -> None:
    output = Output()
    _ = await paused_at(1, output, pcm(1, 2, 3, 4))
    assert output.heard == [[1], [2], "stop", "paused", [3], [4]]


async def test_a_paused_track_resumes_with_what_was_queued_and_not_heard() -> None:
    output = Output(held=[2])
    _ = await paused_at(1, output, pcm(1, 2, 3, 4))
    assert output.heard == [[1], [2], "stop", "paused", [2], [3], [4]]


async def test_a_track_paused_twice_resumes_once() -> None:
    output = Output()
    _ = await paused_at(1, output, pcm(1, 2, 3, 4), again=True)
    assert output.heard == [[1], [2], "stop", "paused", [3], [4]]


async def test_a_paused_live_track_is_opened_again() -> None:
    output = Output()
    played = await paused_at(1, output, pcm(1, 2, 3, 4), track=RADIO)
    assert isinstance(played.decode, Decoder)
    assert (played.decode.asked, output.heard[4:]) == (["radio", "radio"], [[1], [2], [3], [4]])


@dataclass
class Gated:
    gate: threading.Event
    passes: int = 0

    def __call__(self, _track: Track, _start: float, /) -> Iterator[bytes | Broken]:
        self.passes += 1
        return self._behind_the_gate() if self.passes == 1 else iter((pcm(1),))

    def _behind_the_gate(self) -> Iterator[bytes | Broken]:
        _ = self.gate.wait(timeout=5)
        yield pcm(9)


async def test_a_live_track_paused_while_it_is_read_forgets_what_was_read() -> None:
    output, gate = Output(), threading.Event()
    played = player(output)
    played.decode = Gated(gate)
    with anyio.fail_after(5):
        async with anyio.create_task_group() as tasks:

            async def playing() -> None:
                _ = await played.play(RADIO, rising=False, resumed=False)

            _ = tasks.start_soon(playing)
            await anyio.sleep(0.05)
            await played.pause()
            gate.set()
            await anyio.sleep(0.05)
            await played.resume()
    assert output.heard == ["stop", [1]]


async def test_a_track_cut_short_while_paused_does_not_fall_again() -> None:
    output = Output()
    clock = Clock()
    played = player(output, LOUD, clock=clock, fall=1.0)
    with anyio.CancelScope() as scope:

        async def pausing() -> None:
            await played.pause()
            scope.cancel()

        clock.at[1] = pausing
        _ = await played.play(SONG, rising=False, resumed=False)
    assert output.heard.count("stop") == 1


async def test_a_pause_and_a_resume_at_once_go_on() -> None:
    output = Output()
    clock = Clock()
    played = player(output, pcm(1, 2, 3), clock=clock)

    async def pausing_and_resuming() -> None:
        await played.pause()
        await played.resume()

    clock.at[1] = pausing_and_resuming
    _ = await played.play(SONG, rising=False, resumed=False)
    assert output.heard == [[1], [2], "stop", [3]]


async def test_pausing_while_nothing_plays_does_nothing() -> None:
    output = Output()
    await player(output).pause()
    assert output.heard == []


async def test_resuming_while_nothing_is_paused_does_nothing() -> None:
    output = Output()
    await player(output).resume()
    assert output.heard == []


@dataclass
class Tape:
    sound: list[int]

    def __call__(self, _track: Track, start: float, /) -> Iterator[bytes | Broken]:
        return iter([pcm(*self.sound[round(start * RATE) :])])


OTHER = Track(location="/other.mp3", shown="/other.mp3", live=False, timeout=None)


async def left_then(
    output: Output, *plays: tuple[Track, bool], fall: float = 0.0, sleeps: int = 1
) -> list[str | list[int]]:
    clock = Clock()
    played = player(output, clock=clock, fall=fall)
    played.decode = Tape([1, 2, 3, 4, 5, 6])
    with anyio.CancelScope() as scope:

        async def cut() -> None:
            scope.cancel()
            await anyio.lowlevel.checkpoint()

        clock.at[sleeps] = cut
        _ = await played.play(SONG, rising=False, resumed=True)
    output.heard.clear()
    for track, resumed in plays:
        _ = await played.play(track, rising=False, resumed=resumed)
    return output.heard


async def test_a_track_cut_short_to_be_resumed_goes_on_from_there() -> None:
    assert await left_then(Output(), (SONG, True)) == [[3], [4], [5], [6]]


async def test_a_resumed_track_goes_back_to_what_was_queued_and_not_heard() -> None:
    assert await left_then(Output(held=[2]), (SONG, True)) == [[2], [3], [4], [5], [6]]


async def test_a_resumed_track_goes_on_after_the_fall_that_ended_it() -> None:
    assert await left_then(Output(), (SONG, True), fall=1.0) == [[5], [6]]


async def test_a_track_not_asked_to_be_resumed_starts_over() -> None:
    assert await left_then(Output(), (SONG, False)) == [[1], [2], [3], [4], [5], [6]]


async def test_another_track_does_not_start_where_one_was_left() -> None:
    assert await left_then(Output(), (OTHER, True)) == [[1], [2], [3], [4], [5], [6]]


async def test_a_resumed_track_that_ended_starts_over() -> None:
    assert await left_then(Output(), (SONG, True), (SONG, True)) == [[3], [4], [5], [6], [1], [2], [3], [4], [5], [6]]


async def test_a_track_played_meanwhile_leaves_the_resumed_one_where_it_was() -> None:
    heard = await left_then(Output(), (OTHER, False), (SONG, True))
    assert heard[-4:] == [[3], [4], [5], [6]]
