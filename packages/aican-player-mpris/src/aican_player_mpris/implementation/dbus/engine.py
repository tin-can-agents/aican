import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_player.track import Ended
from dbus_fast import DBusFastError, Message, MessageType, Variant
from dbus_fast.aio import MessageBus

from aican_player_mpris.domain.playback import NOT_STARTED, Playback, gone, told

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_player.ports import Output, Player
    from aican_player.track import Fades, Track

BUS: Final = "org.freedesktop.DBus"
BUS_PATH: Final = "/org/freedesktop/DBus"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
PREFIX: Final = "org.mpris.MediaPlayer2."
PATH: Final = "/org/mpris/MediaPlayer2"
INTERFACE: Final = "org.mpris.MediaPlayer2.Player"
LAST_WORD: Final = 2.0

logger = logging.getLogger(__name__)


def _rule(sender: str, interface: str, member: str, argument: str) -> str:
    return f"type='signal',sender='{sender}',interface='{interface}',member='{member}',arg0='{argument}'"


def _rules(name: str) -> tuple[str, str]:
    return (
        _rule(name, PROPERTIES, "PropertiesChanged", INTERFACE),
        _rule(BUS, BUS, "NameOwnerChanged", name),
    )


def _bus_call(member: str, signature: str, body: list[object]) -> Message:
    return Message(destination=BUS, path=BUS_PATH, interface=BUS, member=member, signature=signature, body=body)


def uri_of(location: str) -> str:
    return location if "://" in location else Path(location).absolute().as_uri()


@dataclass(frozen=True, slots=True, kw_only=True)
class _Left:
    track: Track
    at: int


@dataclass(slots=True)
class _Following:
    playback: Playback = NOT_STARTED
    changed: anyio.Event = field(default_factory=anyio.Event)

    def become(self, playback: Playback) -> None:
        self.playback = playback
        changed, self.changed = self.changed, anyio.Event()
        changed.set()

    async def until(self, reached: Callable[[Playback], bool]) -> None:
        while not reached(self.playback):
            await self.changed.wait()


def _after(playback: Playback, name: str, message: Message) -> Playback:
    match message.member, cast("list[object]", message.body):
        case "NameOwnerChanged", [str() as owned, _, ""] if owned == name:
            return gone(playback)
        case "PropertiesChanged", [_, {"PlaybackStatus": Variant(value=str() as status)}, _]:
            return told(playback, status)
        case _:
            return playback


def _started(playback: Playback) -> bool:
    return playback.started or playback.over


def _over(playback: Playback) -> bool:
    return playback.over


@dataclass(slots=True, kw_only=True)
class MprisPlayer:
    bus: MessageBus
    name: str
    patience: float
    following: _Following | None = None
    left: _Left | None = None

    def heard(self, message: Message) -> None:
        if self.following is not None and message.message_type is MessageType.SIGNAL:
            self.following.become(_after(self.following.playback, self.name, message))

    async def _answer(self, message: Message) -> Message | str:
        answer: Message | str = "no answer"
        with anyio.move_on_after(self.patience):
            try:
                answer = await self.bus.call(message)
            except (DBusFastError, OSError, EOFError) as error:
                return type(error).__name__
        match answer:
            case Message(message_type=MessageType.ERROR) as refused:
                return refused.error_name or "an error without a name"
            case given:
                return given

    async def _ask(self, member: str, signature: str = "", *body: object, interface: str = INTERFACE) -> Message | str:
        return await self._answer(
            Message(
                destination=self.name,
                path=PATH,
                interface=interface,
                member=member,
                signature=signature,
                body=list(body),
            )
        )

    async def _status(self, following: _Following) -> None:
        match await self._ask("Get", "ss", INTERFACE, "PlaybackStatus", interface=PROPERTIES):
            case Message(body=[Variant(value=str() as status)]):
                following.become(told(following.playback, status))
            case _:
                return

    async def _told(self, member: str, signature: str = "", *body: object) -> None:
        answer = await self._ask(member, signature, *body)
        if isinstance(answer, str):
            logger.warning("%s of %s refused: %s", member, self.name, answer)

    def _taken_up(self, track: Track) -> int:
        left, self.left = self.left, None
        return left.at if left is not None and left.track == track else 0

    async def _position(self, following: _Following, start: int) -> int:
        if following.playback.started:
            match await self._ask("Get", "ss", INTERFACE, "Position", interface=PROPERTIES):
                case Message(body=[Variant(value=int() as position)]):
                    return position
                case _:
                    return start
        return start

    async def _leave(self, track: Track, following: _Following, start: int) -> None:
        at = start
        with anyio.move_on_after(LAST_WORD, shield=True):
            at = await self._position(following, start)
        self.left = _Left(track=track, at=at)

    async def play(self, track: Track, /, *, rising: bool, resumed: bool) -> Ended:
        del rising
        following = _Following()
        self.following = following
        start = self._taken_up(track) if resumed else 0
        try:
            return await self._played(track, following, start)
        except anyio.get_cancelled_exc_class():
            if resumed:
                await self._leave(track, following, start)
            with anyio.move_on_after(LAST_WORD, shield=True):
                await self._told("Stop")
            raise
        finally:
            self.following = None

    async def _played(self, track: Track, following: _Following, start: int) -> Ended:
        for key, value in (("LoopStatus", Variant("s", "None")), ("Shuffle", Variant("b", value=False))):
            _ = await self._ask("Set", "ssv", INTERFACE, key, value, interface=PROPERTIES)
        answer = await self._ask("OpenUri", "s", uri_of(track.location))
        if isinstance(answer, str):
            return Ended(heard=False, reason=f"{self.name} did not open {track.shown}: {answer}")
        await self._status(following)
        with anyio.move_on_after(self.patience):
            await following.until(_started)
        if not following.playback.started:
            await self._told("Stop")
            return Ended(heard=False, reason=f"{self.name} did not start {track.shown}")
        if start > 0:
            await self._told("Seek", "x", start)
        await following.until(_over)
        return Ended(heard=True, reason=None)

    async def pause(self) -> None:
        if self.following is not None:
            await self._told("Pause")

    async def resume(self) -> None:
        if self.following is not None:
            await self._told("Play")


@dataclass(frozen=True, slots=True, kw_only=True)
class MprisPlayers:
    bus: MessageBus
    name: str
    patience: float

    def player(self, _output: Output, _fades: Callable[[], Fades], /) -> Player:
        player = MprisPlayer(bus=self.bus, name=self.name, patience=self.patience)
        self.bus.add_message_handler(player.heard)
        return player


@asynccontextmanager
async def opened_players(address: str | None, player: str, patience: float) -> AsyncGenerator[MprisPlayers]:
    name = f"{PREFIX}{player}"
    try:
        bus = await MessageBus(bus_address=address).connect()
    except (DBusFastError, ValueError) as error:
        raise OSError(str(error)) from error
    try:
        for rule in _rules(name):
            _ = await bus.call(_bus_call("AddMatch", "s", [rule]))
        yield MprisPlayers(bus=bus, name=name, patience=patience)
    finally:
        bus.disconnect()
