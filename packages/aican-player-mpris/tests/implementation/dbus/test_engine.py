from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_player.ports import Player
from aican_player.track import Ended, Fades, Track
from aican_player_mpris.implementation.dbus.engine import opened_players, uri_of
from aican_testing.session_bus import running_bus
from anyio.abc import Process
from dbus_fast import Message, MessageType, Variant
from dbus_fast.aio import MessageBus

pytestmark = pytest.mark.anyio

NAME: Final = "org.mpris.MediaPlayer2.fake"
PATH: Final = "/org/mpris/MediaPlayer2"
INTERFACE: Final = "org.mpris.MediaPlayer2.Player"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
SONG: Final = Track(location="/music/so what.mp3", shown="/music/so what.mp3", live=False, timeout=None)
SIGNED: Final = Track(location="https://example.org/a?t=secret", shown="example.org/a", live=False, timeout=None)
PATIENCE: Final = 5.0


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def stoppable_bus(tmp_path: Path) -> AsyncIterator[tuple[str, Process]]:
    async with running_bus(tmp_path) as running:
        yield running


@pytest.fixture
def bus(stoppable_bus: tuple[str, Process]) -> str:
    return stoppable_bus[0]


class Output:
    def play(self, pcm: bytes, /) -> None:
        pytest.fail(f"{len(pcm)} bytes were played in the call")

    def stop(self) -> None:
        pytest.fail("the call was stopped")

    def queued(self) -> int:
        return 0

    def treated[U](self, frames: Iterator[bytes | U], /) -> Iterator[bytes | U]:
        return frames


async def polled(condition: Callable[[], bool]) -> None:
    if condition():
        return
    await anyio.sleep(0.01)
    await polled(condition)


@dataclass(slots=True)
class Fake:
    service: MessageBus
    status: str = "Stopped"
    refusing: bool = False
    silent: bool = False
    statusless: bool = False
    positionless: bool = False
    told: list[str] = field(default_factory=list[str])

    def answer(self, message: Message) -> Message | bool | None:
        if message.message_type is not MessageType.METHOD_CALL or message.path != PATH:
            return None
        member, body = message.member or "", cast("list[object]", message.body)
        match member:
            case "Get" if body[1] == "Position" and not self.positionless:
                return Message.new_method_return(message, "v", [Variant("x", 42_000_000)])
            case "Get" if self.statusless or self.positionless:
                return Message.new_error(message, "org.example.NoStatus", "")
            case "Get":
                return Message.new_method_return(message, "v", [Variant("s", self.status)])
            case "Set":
                self.told.append(f"Set {body[1]}")
            case "OpenUri":
                self.told.append(f"OpenUri {body[0]}")
            case "Seek":
                self.told.append(f"Seek {body[0]}")
            case _:
                self.told.append(member)
        if self.refusing:
            return Message.new_error(message, "org.example.Refused", "t=secret")
        return True if self.silent else Message.new_method_return(message)

    async def become(self, status: str) -> None:
        self.status = status
        await self.signal({"PlaybackStatus": Variant("s", status)})

    async def signal(self, changed: dict[str, Variant]) -> None:
        send = cast("Callable[[MessageBus, Message], Awaitable[object]]", MessageBus.send)
        body: list[object] = [INTERFACE, changed, []]
        _ = await send(self.service, Message.new_signal(PATH, PROPERTIES, "PropertiesChanged", "sa{sv}as", body))

    async def until(self, told: str) -> None:
        with anyio.fail_after(PATIENCE):
            await polled(lambda: told in self.told)


@asynccontextmanager
async def fake(address: str, status: str = "Stopped") -> AsyncGenerator[Fake]:
    service = await MessageBus(bus_address=address).connect()
    served = Fake(service, status)
    service.add_message_handler(served.answer)
    _ = await service.request_name(NAME)
    yield served
    service.disconnect()


@asynccontextmanager
async def connected(address: str, patience: float = PATIENCE) -> AsyncGenerator[Player]:
    async with opened_players(address, "fake", patience) as players:
        yield players.player(Output(), lambda: Fades(rise=0.0, fall=0.0))


@dataclass(slots=True)
class Playing:
    ended: Ended | None = None


@asynccontextmanager
async def playing(player: Player, track: Track = SONG, *, resumed: bool = False) -> AsyncGenerator[Playing]:
    seen = Playing()

    async def play() -> None:
        seen.ended = await player.play(track, rising=True, resumed=resumed)

    with anyio.fail_after(PATIENCE):
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(play)
            yield seen


async def test_a_track_is_opened_by_its_uri_in_a_player_that_neither_loops_nor_shuffles(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player):
        await served.until("OpenUri file:///music/so%20what.mp3")
        await served.become("Playing")
        await served.become("Stopped")
    assert served.told[:3] == ["Set LoopStatus", "Set Shuffle", "OpenUri file:///music/so%20what.mp3"]


async def test_a_track_is_heard_until_the_player_stops(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player) as seen:
        await served.until("OpenUri file:///music/so%20what.mp3")
        await served.become("Playing")
        await served.become("Paused")
        await served.signal({"Volume": Variant("d", 1.0)})
        await served.become("Stopped")
    assert seen.ended == Ended(heard=True, reason=None)


async def test_a_player_that_played_already_is_heard(bus: str) -> None:
    async with fake(bus, "Playing") as served, connected(bus) as player, playing(player) as seen:
        await served.until("OpenUri file:///music/so%20what.mp3")
        await anyio.sleep(0.05)
        await served.become("Stopped")
    assert seen.ended == Ended(heard=True, reason=None)


async def test_a_player_that_does_not_tell_its_status_is_heard_once_it_changes(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player) as seen:
        served.statusless = True
        await served.until("OpenUri file:///music/so%20what.mp3")
        await anyio.sleep(0.05)
        await served.become("Playing")
        await served.become("Stopped")
    assert seen.ended == Ended(heard=True, reason=None)


async def test_a_player_that_leaves_ends_the_track(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player) as seen:
        await served.until("OpenUri file:///music/so%20what.mp3")
        await served.become("Playing")
        await anyio.sleep(0.05)
        served.service.disconnect()
    assert seen.ended == Ended(heard=True, reason=None)


async def test_a_player_that_never_starts_the_track_is_stopped_and_not_heard(bus: str) -> None:
    async with fake(bus) as served, connected(bus, patience=0.2) as player:
        ended = await player.play(SIGNED, rising=True, resumed=False)
    assert (ended, served.told[-1]) == (Ended(heard=False, reason=f"{NAME} did not start example.org/a"), "Stop")


async def test_a_player_that_refuses_the_track_says_why_without_its_address(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        served.refusing = True
        ended = await player.play(SIGNED, rising=True, resumed=False)
    assert ended == Ended(heard=False, reason=f"{NAME} did not open example.org/a: org.example.Refused")


async def test_a_player_that_does_not_answer_is_not_waited_for(bus: str) -> None:
    async with fake(bus) as served, connected(bus, patience=0.1) as player:
        served.silent = True
        ended = await player.play(SIGNED, rising=True, resumed=False)
    assert ended == Ended(heard=False, reason=f"{NAME} did not open example.org/a: no answer")


async def test_a_bus_that_goes_away_ends_the_track(stoppable_bus: tuple[str, Process]) -> None:
    address, daemon = stoppable_bus
    async with connected(address) as player:
        daemon.terminate()
        _ = await daemon.wait()
        assert not (await player.play(SONG, rising=True, resumed=False)).heard


async def test_a_track_cut_short_stops_the_player(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, anyio.create_task_group() as tasks:

        async def play() -> None:
            _ = await player.play(SONG, rising=True, resumed=False)

        _ = tasks.start_soon(play)
        await served.until("OpenUri file:///music/so%20what.mp3")
        tasks.cancel_scope.cancel()
    assert served.told[-1] == "Stop"


async def test_a_track_is_paused_and_resumed(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player):
        await served.until("OpenUri file:///music/so%20what.mp3")
        await served.become("Playing")
        await player.pause()
        await player.resume()
        await served.become("Stopped")
    assert served.told[-2:] == ["Pause", "Play"]


async def test_a_refusal_to_pause_is_logged(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    async with fake(bus) as served, connected(bus) as player, playing(player):
        await served.until("OpenUri file:///music/so%20what.mp3")
        await served.become("Playing")
        served.refusing = True
        await player.pause()
        await served.become("Stopped")
    assert f"Pause of {NAME} refused: org.example.Refused" in caplog.text


async def test_the_player_of_the_user_is_left_alone_while_nothing_plays(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await player.pause()
        await player.resume()
        await served.become("Playing")
    assert served.told == []


@pytest.mark.parametrize(
    ("location", "uri"), [("/a b.mp3", "file:///a%20b.mp3"), ("https://example.org/a", "https://example.org/a")]
)
def test_a_location_is_given_as_a_uri(location: str, uri: str) -> None:
    assert uri_of(location) == uri


URI: Final = "OpenUri file:///music/so%20what.mp3"


async def left(served: Fake, player: Player, *, resumed: bool = True) -> None:
    async with anyio.create_task_group() as tasks:

        async def play() -> None:
            _ = await player.play(SONG, rising=True, resumed=resumed)

        _ = tasks.start_soon(play)
        await served.until(URI)
        await served.become("Playing")
        await anyio.sleep(0.05)
        tasks.cancel_scope.cancel()
    served.status = "Stopped"
    served.told.clear()


async def played_again(served: Fake, player: Player, track: Track = SONG, *, resumed: bool = True) -> list[str]:
    async with playing(player, track, resumed=resumed):
        await served.until(f"OpenUri {uri_of(track.location)}")
        await served.become("Playing")
        await anyio.sleep(0.05)
        await served.become("Stopped")
    return [told for told in served.told if told.startswith("Seek")]


async def test_a_track_cut_short_to_be_resumed_goes_on_from_there(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await left(served, player)
        assert await played_again(served, player) == ["Seek 42000000"]


async def test_a_track_cut_short_not_to_be_resumed_starts_over(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await left(served, player, resumed=False)
        assert await played_again(served, player) == []


async def test_a_resumed_track_that_ended_starts_over(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await left(served, player)
        _ = await played_again(served, player)
        served.told.clear()
        assert await played_again(served, player) == []


async def test_another_track_does_not_start_where_one_was_left(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await left(served, player)
        assert await played_again(served, player, SIGNED) == []


async def test_a_player_that_does_not_tell_its_position_starts_the_track_over(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        served.positionless = True
        await left(served, player)
        assert await played_again(served, player) == []


async def test_a_track_cut_before_it_started_again_keeps_where_it_was_left(bus: str) -> None:
    async with fake(bus) as served, connected(bus) as player:
        await left(served, player)
        with anyio.move_on_after(0.05):
            _ = await player.play(SONG, rising=True, resumed=True)
        served.told.clear()
        assert await played_again(served, player) == ["Seek 42000000"]
