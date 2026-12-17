import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from html import escape
from html.parser import HTMLParser
from itertools import count
from typing import TYPE_CHECKING, Protocol, override

from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.capabilities import NO_CAPABILITIES, Capabilities
from aican_transport.received import Frame, SpeakerJoined, SpeakerLeft, Stalled, TransmissionEnded, Written
from pymumble_rev import MumbleError, events, opus

from aican_transport_mumble.domain.speakers import identified, removal
from aican_transport_mumble.domain.stalls import NOTHING_HEARD, RECOVERY_WINDOW, Following, Heard, followed
from aican_transport_mumble.implementation.mumble.inbox import QUEUE, Inbox

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Publish
    from aican_transport.ports import Outgoing
    from aican_transport.received import Received, Speaker
    from pymumble_rev import ServerState, User

    from aican_transport_mumble.domain.stalls import Recovery, Stall

logger = logging.getLogger(__name__)


def _log_recovery(recovery: Recovery | None) -> None:
    if recovery is not None:
        logger.info(
            "after the stall, %.2f s of audio arrived within %.0f ms (%.1fx real time)",
            recovery.audio,
            RECOVERY_WINDOW * 1000,
            recovery.pace,
        )


def speaker_of(user: User) -> Speaker:
    return identified(user.cert_hash, user.session, user.name)


def _removal(event: events.UserLeft) -> str:
    return removal(event.actor, event.reason, banned=event.ban)


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    @override
    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.parts.append("\n")


def plain(message: str) -> str:
    text = _Text()
    text.feed(message)
    text.close()
    return "".join(text.parts)


def written(state: ServerState, event: events.TextMessage) -> list[Received]:
    here, actor = state.myself, event.actor
    if here is None or actor is None or actor not in state.users or here.channel_id not in event.channel_ids:
        return []
    return [Written(speaker=speaker_of(state.users[actor]), text=plain(event.message))]


def _report_presence(event: events.Event) -> None:
    match event:
        case events.UserJoined(user=user):
            logger.info("%r joined, session %d", user.name, user.session)
        case events.UserLeft(user=user):
            logger.info("%r left, session %d%s", user.name, user.session, _removal(event))
        case events.UserUpdated(user=user, changed=changed) if "channel_id" in changed:
            logger.info("%r moved to channel %d, session %d", user.name, user.channel_id, user.session)
        case _:
            pass


@dataclass(slots=True, kw_only=True)
class Voice:
    decoder: opus.Decoder = field(default_factory=lambda: opus.Decoder(channels=1))
    following: Following = NOTHING_HEARD


@dataclass(slots=True, kw_only=True)
class Counted:
    samples: int = 0


class Client(Protocol):
    @property
    def state(self) -> ServerState: ...
    @property
    def close_reason(self) -> str | None: ...
    def events(self) -> AsyncIterator[events.Event]: ...
    def play(self, source: Sent, /) -> object: ...
    async def send_text(self, message: str, /, *, channel_ids: Iterable[int]) -> None: ...


type Session = Callable[[Client], Awaitable[None]]


def _stalled(stalled: Stall | None, heard: Heard) -> list[Received]:
    if stalled is None:
        return []
    logger.info(
        "audio stalled %.0f ms before frame %d, %d frames skipped",
        stalled.waited * 1000,
        heard.frame_number,
        stalled.frames_skipped,
    )
    return [Stalled(waited=stalled.waited)]


def _hear(
    voice: Voice, event: events.AudioReceived, speaker: Speaker, clock: Callable[[], float], counted: Counted
) -> list[Received]:
    pcm = voice.decoder.decode(event.opus_data)
    heard = Heard(samples=len(pcm) // 2, at=clock(), frame_number=event.frame_number, last=event.is_terminator)
    step = followed(voice.following, heard, counted.samples)
    _log_recovery(step.ended)
    carried = _stalled(step.stalled, heard)
    counted.samples = step.position + heard.samples
    carried.append(Frame(pcm=pcm, at=heard.at, position=step.position, speaker=speaker))
    if event.is_terminator:
        carried.append(TransmissionEnded(speaker=speaker))
        voice.decoder = opus.Decoder(channels=1)
    voice.following = step.following
    return carried


def there(state: ServerState) -> frozenset[Speaker]:
    myself = state.myself
    if myself is None:
        return frozenset()
    return frozenset(speaker_of(user) for user in state.users_in(myself.channel_id) if user.session != myself.session)


@dataclass(slots=True, kw_only=True)
class Presence:
    known: frozenset[Speaker] = frozenset()

    def moved(self, now: frozenset[Speaker]) -> list[Received]:
        before, self.known = self.known, now
        return [
            *(SpeakerLeft(speaker=speaker) for speaker in sorted(before - now, key=_id)),
            *(SpeakerJoined(speaker=speaker) for speaker in sorted(now - before, key=_id)),
        ]


def _id(speaker: Speaker) -> str:
    return speaker.id


async def pump(
    client: Client,
    deliver: Callable[[Received], None],
    clock: Callable[[], float],
    counted: Counted,
    presence: Presence,
) -> None:
    voices: dict[int, Voice] = {}
    for each in presence.moved(there(client.state)):
        deliver(each)
    async for event in client.events():
        _report_presence(event)
        match event:
            case events.UserJoined() | events.UserUpdated():
                carried = presence.moved(there(client.state))
            case events.UserLeft(user=user):
                _ = voices.pop(user.session, None)
                carried = presence.moved(there(client.state))
            case events.AudioReceived(sender_session=session) if session in client.state.users:
                voice = voices.setdefault(session, Voice())
                carried = _hear(voice, event, speaker_of(client.state.users[session]), clock, counted)
            case events.TextMessage():
                carried = written(client.state, event)
            case _:
                carried = []
        for each in carried:
            deliver(each)


@dataclass(frozen=True, slots=True, kw_only=True)
class Sent:
    outgoing: Callable[[], Outgoing | None]
    clock: Callable[[], float]

    def read(self, size: int) -> bytes:
        outgoing = self.outgoing()
        return b"" if outgoing is None else outgoing(size, self.clock())


@dataclass(slots=True, kw_only=True)
class Mumble:
    connection: Callable[[Session], Awaitable[None]]
    clock: Callable[[], float]
    publish: Publish
    brick: str
    carrying: Outgoing | None = None
    inbox: Inbox | None = None
    client: Client | None = None
    counted: Counted = field(default_factory=Counted)
    presence: Presence = field(default_factory=Presence)
    connections: Iterator[int] = field(default_factory=count)

    @property
    def capabilities(self) -> Capabilities:
        return replace(NO_CAPABILITIES, several_speakers=True, tells_presence=True, carries_text=True)

    async def run(self) -> None:
        await self.connection(self._session)

    async def _session(self, client: Client) -> None:
        if next(self.connections):
            logger.info("reconnected to the transport")
        _ = client.play(Sent(outgoing=self._outgoing, clock=self.clock))
        await self.publish(Ready(brick=self.brick))
        self.client = client
        try:
            await pump(client, self._deliver, self.clock, self.counted, self.presence)
        finally:
            self.client = None
        reason = client.close_reason
        logger.info("disconnected from the transport (%r), reconnecting", reason)
        problem = Problem(
            category=Category.RECOVERING,
            message="disconnected from the Mumble server, reconnecting",
            detail=f"{reason}",
        )
        await self.publish(Failed(brick=self.brick, problem=problem))

    def _outgoing(self) -> Outgoing | None:
        return self.carrying

    def _tell_presence(self, client: Client) -> None:
        for each in self.presence.moved(there(client.state)):
            self._deliver(each)

    def _deliver(self, item: Received) -> None:
        if self.inbox is not None:
            self.inbox.put(item)

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        inbox = Inbox(QUEUE)
        self.carrying, self.inbox = outgoing, inbox
        self.presence.known = frozenset()
        if self.client is not None:
            self._tell_presence(self.client)
        try:
            while True:
                yield await inbox.next()
        finally:
            self.carrying, self.inbox = None, None

    def discard(self) -> None:
        return None

    async def write(self, text: str, /) -> bool:
        here = None if self.client is None else self.client.state.myself
        if self.client is None or here is None:
            return False
        try:
            await self.client.send_text(escape(text, quote=False), channel_ids=(here.channel_id,))
        except MumbleError as error:
            logger.warning("the message could not be written on the Mumble server: %s", error)
            return False
        return True
