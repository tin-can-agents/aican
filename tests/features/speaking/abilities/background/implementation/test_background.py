from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest

from aican.features.speaking.abilities.background.domain.ports import Player, Source
from aican.features.speaking.abilities.background.domain.reading import Mode, Reading
from aican.features.speaking.abilities.background.implementation.background import Background, Reader
from aican.features.speaking.domain.audio import AudioRefused

pytestmark = pytest.mark.anyio

HOLD = "hold_music"
STARTUP = "startup_music"
PATIENCE = 5.0
REFUSED = AudioRefused(reason="the server is down")


@dataclass(frozen=True)
class Song:
    label: str
    live: bool = False

    @property
    def key(self) -> str:
        return self.label


type Songs = tuple[Song, ...]


def songs(*labels: str) -> Songs:
    return tuple(Song(label) for label in labels)


@dataclass(frozen=True)
class End:
    heard: bool = True
    reason: str | None = None


@dataclass
class Passes:
    passes: list[Songs | AudioRefused]

    async def tracks(self) -> Songs | AudioRefused:
        await anyio.lowlevel.checkpoint()
        return self.passes.pop(0) if len(self.passes) > 1 else self.passes[0]


@dataclass
class Deck:
    ends: dict[str, End] = field(default_factory=dict[str, End])
    told: list[str] = field(default_factory=list[str])
    ending: anyio.Event = field(default_factory=anyio.Event)

    async def play(self, track: Song, /, *, rising: bool, resumed: bool) -> End:
        self.told.append(", ".join((track.label, *(("rising",) if rising else ()), *(("resumed",) if resumed else ()))))
        if track.label not in self.ends:
            await self.ending.wait()
            self.ending = anyio.Event()
        await anyio.lowlevel.checkpoint()
        return self.ends.get(track.label, End())

    async def pause(self) -> None:
        await anyio.lowlevel.checkpoint()
        self.told.append("pause")

    async def resume(self) -> None:
        await anyio.lowlevel.checkpoint()
        self.told.append("resume")

    def end(self) -> None:
        self.ending.set()


def filled(deck: Deck, source: Passes) -> tuple[Player[Song], Source[Song]]:
    return deck, source


def backwards(tracks: Songs) -> Songs:
    return tracks[::-1]


def reader(
    *passes: Songs | AudioRefused,
    name: str = "hold music",
    mode: Mode = Mode.IN_ORDER,
    repeat: bool = True,
    resumes: bool = False,
) -> Reader[Song]:
    return Reader(
        name=name,
        source=Passes(list(passes)),
        reading=Reading(mode=mode, repeat=repeat),
        resumes=resumes,
        draw=backwards,
    )


def listening(*passes: Songs | AudioRefused, repeat: bool = False) -> Reader[Song]:
    return reader(*passes, name="listening", repeat=repeat)


async def polled(condition: Callable[[], bool]) -> None:
    if condition():
        return
    await anyio.sleep(0.001)
    await polled(condition)


async def settled() -> None:
    await anyio.wait_all_tasks_blocked()


@dataclass
class Stage:
    background: Background[Song]
    deck: Deck

    async def until(self, *told: str) -> None:
        with anyio.fail_after(PATIENCE):
            await polled(lambda: self.deck.told == list(told))


@asynccontextmanager
async def staged(hold: Reader[Song] | None, ends: dict[str, End] | None = None) -> AsyncGenerator[Stage]:
    deck = Deck(ends=ends or {})
    background = Background(player=deck)
    background.renew(HOLD, hold)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(background.run)
        await settled()
        yield Stage(background, deck)
        await settled()
        tasks.cancel_scope.cancel()


async def test_nothing_plays_until_the_hold() -> None:
    async with staged(reader(songs("a"))) as stage:
        await settled()
        await stage.until()


async def test_a_hold_plays_the_tracks_of_its_source_the_first_one_rising() -> None:
    async with staged(reader(songs("a", "b"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.deck.end()
        await stage.until("a, rising", "b")


async def test_a_hold_without_a_source_plays_nothing() -> None:
    async with staged(None) as stage:
        stage.background.hold(HOLD)
        await settled()
        await stage.until()


async def test_a_hold_resumes_at_the_next_track() -> None:
    async with staged(reader(songs("a", "b"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.release(HOLD)
        await settled()
        stage.background.hold(HOLD)
        await stage.until("a, rising", "b, rising")


async def held_twice(hold: Reader[Song], *told: str) -> None:
    async with staged(hold) as stage:
        stage.background.hold(HOLD)
        await stage.until(*told[:1])
        stage.background.release(HOLD)
        await settled()
        stage.background.hold(HOLD)
        await stage.until(*told)


@pytest.mark.parametrize("repeat", [True, False])
async def test_a_hold_resumes_the_only_track_of_the_hold_music(*, repeat: bool) -> None:
    await held_twice(reader(songs("a"), repeat=repeat, resumes=True), "a, rising, resumed", "a, rising, resumed")


async def test_a_hold_resumes_no_track_among_several() -> None:
    await held_twice(reader(songs("a", "b"), resumes=True), "a, rising", "b, rising")


async def test_a_hold_resumes_no_live_track() -> None:
    await held_twice(reader((Song("a", live=True),), resumes=True), "a, rising", "a, rising")


async def test_the_only_track_of_the_hold_music_played_whole_is_played_again() -> None:
    async with staged(reader(songs("a"), resumes=True)) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising, resumed")
        stage.deck.end()
        await stage.until("a, rising, resumed", "a, resumed")


async def test_the_end_of_another_hold_leaves_the_running_one() -> None:
    async with staged(reader(songs("a"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.release(STARTUP)
        await settled()
        assert stage.background.playing is not None


async def test_the_hold_read_once_stays_silent_after_its_last_track_then_starts_over() -> None:
    async with staged(reader(songs("a"), repeat=False), {"a": End()}) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.release(HOLD)
        await settled()
        stage.background.hold(HOLD)
        await stage.until("a, rising", "a, rising")


async def test_a_source_that_refuses_leaves_the_hold_silent(caplog: pytest.LogCaptureFixture) -> None:
    async with staged(reader(REFUSED, songs("a"))) as stage:
        stage.background.hold(HOLD)
        await settled()
        await stage.until()
    assert "hold music silent: the server is down" in caplog.text


async def test_a_source_that_gives_nothing_leaves_the_hold_silent(caplog: pytest.LogCaptureFixture) -> None:
    async with staged(reader(())) as stage:
        stage.background.hold(HOLD)
        await settled()
    assert "hold music silent: nothing to play" in caplog.text


async def test_a_track_without_sound_gives_way_to_the_next_one(caplog: pytest.LogCaptureFixture) -> None:
    async with staged(reader(songs("a", "b")), {"a": End(heard=False)}) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising", "b")
    assert "hold music: a gave no sound: it is empty" in caplog.text


async def test_three_tracks_without_sound_in_a_row_leave_the_hold_silent() -> None:
    broken = End(heard=False, reason="no such file")
    async with staged(reader(songs("a", "b")), {"a": broken, "b": broken}) as stage:
        stage.background.hold(HOLD)
        await settled()
        await stage.until("a, rising", "b", "a")


async def test_a_track_cut_after_its_sound_gives_way_to_the_next_one(caplog: pytest.LogCaptureFixture) -> None:
    async with staged(reader(songs("a", "b")), {"a": End(reason="the stream was cut")}) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising", "b")
    assert "hold music cut short: a: the stream was cut" in caplog.text


async def test_a_live_track_goes_on_whatever_is_set() -> None:
    radio = (Song("radio", live=True),)
    async with staged(reader(radio, repeat=False), {"radio": End()}) as stage:
        stage.background.hold(HOLD)
        with anyio.fail_after(PATIENCE):
            await polled(lambda: len(stage.deck.told) > 2)
        stage.background.release(HOLD)


async def test_a_reload_of_the_source_is_taken_by_the_next_hold() -> None:
    async with staged(reader(songs("a"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.renew(HOLD, reader(songs("z")))
        await settled()
        await stage.until("a, rising")
        stage.background.release(HOLD)
        await settled()
        stage.background.hold(HOLD)
        await stage.until("a, rising", "z, rising")


async def test_a_listening_replaces_the_hold_and_goes_on_after_it() -> None:
    async with staged(reader(songs("a"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.listen(listening(songs("x", "y")))
        await stage.until("a, rising", "x, rising")
        stage.background.release(HOLD)
        await settled()
        stage.deck.end()
        await stage.until("a, rising", "x, rising", "y")


async def test_a_listening_starts_without_a_hold() -> None:
    async with staged(None) as stage:
        stage.background.listen(listening(songs("x")))
        await stage.until("x, rising")


async def test_the_hold_comes_back_once_the_listening_is_stopped() -> None:
    async with staged(reader(songs("a", "b"))) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.listen(listening(songs("x")))
        await stage.until("a, rising", "x, rising")
        assert stage.background.stop()
        await stage.until("a, rising", "x, rising", "b, rising")


async def test_the_hold_comes_back_once_the_listening_is_over() -> None:
    async with staged(reader(songs("a")), {"x": End()}) as stage:
        stage.background.hold(HOLD)
        await stage.until("a, rising")
        stage.background.listen(listening(songs("x")))
        await stage.until("a, rising", "x, rising", "a, rising")


async def test_there_is_nothing_to_stop_without_a_listening() -> None:
    async with staged(None) as stage:
        assert not stage.background.stop()


async def test_a_listening_that_repeats_goes_on() -> None:
    async with staged(None, {"x": End()}) as stage:
        stage.background.listen(listening(songs("x", "y"), songs("x", "y"), repeat=True))
        await stage.until("x, rising", "y")
        stage.deck.end()
        await stage.until("x, rising", "y", "x", "y")


async def test_a_stopped_listening_starts_over_when_resumed() -> None:
    async with staged(None, {"x": End()}) as stage:
        stage.background.listen(listening(songs("x", "y")))
        await stage.until("x, rising", "y")
        _ = stage.background.stop()
        await settled()
        assert await stage.background.resume()
        await stage.until("x, rising", "y", "x, rising", "y")


async def test_a_listening_over_starts_over_when_resumed() -> None:
    async with staged(None, {"x": End()}) as stage:
        stage.background.listen(listening(songs("x")))
        await stage.until("x, rising")
        await settled()
        assert await stage.background.resume()
        await stage.until("x, rising", "x, rising")


async def test_a_listening_is_paused_and_resumed_where_it_was() -> None:
    async with staged(reader(songs("a"))) as stage:
        stage.background.listen(listening(songs("x")))
        await stage.until("x, rising")
        assert await stage.background.pause()
        stage.background.hold(HOLD)
        await settled()
        assert await stage.background.resume()
        await stage.until("x, rising", "pause", "resume")


async def test_a_listening_paused_between_two_tracks_waits_for_the_next_one() -> None:
    async with staged(None) as stage:
        stage.background.listen(listening(songs("x", "y")))
        await stage.until("x, rising")
        _ = await stage.background.pause()
        stage.deck.end()
        await settled()
        await stage.until("x, rising", "pause")
        _ = await stage.background.resume()
        await stage.until("x, rising", "pause", "resume", "y")


async def test_there_is_nothing_to_pause_without_a_listening_nor_twice() -> None:
    async with staged(None) as stage:
        assert not await stage.background.pause()
        stage.background.listen(listening(songs("x")))
        assert [await stage.background.pause(), await stage.background.pause()] == [True, False]


async def test_there_is_nothing_to_resume_while_a_listening_plays_or_before_any() -> None:
    async with staged(None) as stage:
        assert not await stage.background.resume()
        stage.background.listen(listening(songs("x")))
        assert not await stage.background.resume()


async def test_a_new_listening_takes_over_a_paused_one() -> None:
    async with staged(None) as stage:
        stage.background.listen(listening(songs("x")))
        await stage.until("x, rising")
        _ = await stage.background.pause()
        stage.background.listen(listening(songs("y")))
        await stage.until("x, rising", "pause", "y, rising")


async def nexts(read: Reader[Song], count: int) -> list[str | AudioRefused | None]:
    given = [await read.next() for _ in range(count)]
    return [each[0].label if isinstance(each, tuple) else each for each in given]


async def test_tracks_are_read_in_order_pass_after_pass() -> None:
    assert await nexts(reader(songs("a", "b", "c")), 5) == ["a", "b", "c", "a", "b"]


async def test_tracks_are_shuffled_by_a_draw() -> None:
    assert await nexts(reader(songs("a", "b", "c"), mode=Mode.SHUFFLED), 3) == ["c", "b", "a"]


async def test_tracks_that_do_not_repeat_end_then_start_over() -> None:
    assert await nexts(reader(songs("a"), repeat=False), 3) == ["a", None, "a"]


async def test_a_source_that_refuses_is_asked_again() -> None:
    assert await nexts(reader(REFUSED, songs("a")), 2) == [REFUSED, "a"]


async def test_reading_in_order_goes_on_after_the_track_just_read() -> None:
    read = reader(songs("a", "b", "c", "d"), mode=Mode.SHUFFLED)
    before = await nexts(read, 2)
    read.read(Mode.IN_ORDER, repeat=True)
    assert [before, await nexts(read, 2)] == [["d", "c"], ["d", "a"]]


async def test_shuffling_draws_the_tracks_left() -> None:
    read = reader(songs("a", "b", "c"))
    before = await nexts(read, 1)
    read.read(Mode.SHUFFLED, repeat=True)
    assert [before, await nexts(read, 2)] == [["a"], ["c", "b"]]


async def test_the_same_mode_leaves_the_tracks_left_as_they_are() -> None:
    read = reader(songs("a", "b", "c"), mode=Mode.SHUFFLED)
    before = await nexts(read, 1)
    read.read(Mode.SHUFFLED, repeat=False)
    assert [before, await nexts(read, 3)] == [["c"], ["b", "a", None]]


async def test_what_is_given_is_read_before_the_source_is_asked() -> None:
    read = reader(songs("z"))
    read.give(songs("a"))
    assert await nexts(read, 2) == ["a", "z"]
