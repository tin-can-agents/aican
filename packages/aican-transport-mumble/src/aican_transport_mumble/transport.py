import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING, Final, Protocol

from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.audio import BLOCK, RATE
from aican_transport.capabilities import Capabilities
from aican_transport.received import Frame, Speaker, SpeakerJoined, SpeakerLeft, Stalled, TransmissionEnded
from pymumble_rev import events, opus

from aican_transport_mumble.inbox import QUEUE, Inbox

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Publish
    from aican_transport.ports import Outgoing
    from aican_transport.received import Received
    from pymumble_rev import ServerState, User

logger = logging.getLogger(__name__)

STALL_THRESHOLD: Final = 0.1
RECOVERY_WINDOW: Final = 0.2


@dataclass(frozen=True, slots=True, kw_only=True)
class Heard:
    samples: int
    at: float
    frame_number: int
    last: bool

    @property
    def audio(self) -> float:
        return self.samples / RATE

    @property
    def frames(self) -> int:
        return round(self.samples / BLOCK)


@dataclass(frozen=True, slots=True, kw_only=True)
class Stall:
    waited: float
    frames_skipped: int


def skipped(previous: Heard | None, heard: Heard) -> int:
    if previous is None or previous.last:
        return 0
    return max(0, heard.frame_number - previous.frame_number - previous.frames)


def stall(previous: Heard | None, heard: Heard) -> Stall | None:
    if previous is None or previous.last or heard.at - previous.at <= STALL_THRESHOLD:
        return None
    return Stall(waited=round(heard.at - previous.at, 6), frames_skipped=skipped(previous, heard))


@dataclass(frozen=True, slots=True, kw_only=True)
class Recovery:
    since: float
    audio: float

    @classmethod
    def after(cls, heard: Heard) -> Recovery:
        return cls(since=heard.at, audio=heard.audio)

    @property
    def pace(self) -> float:
        return self.audio / RECOVERY_WINDOW


def recovered(recovery: Recovery, heard: Heard) -> Recovery | None:
    if heard.at - recovery.since >= RECOVERY_WINDOW:
        return None
    return Recovery(since=recovery.since, audio=round(recovery.audio + heard.audio, 6))


def _log_recovery(recovery: Recovery | None) -> None:
    if recovery is not None:
        logger.info(
            "after the stall, %.2f s of audio arrived within %.0f ms (%.1fx real time)",
            recovery.audio,
            RECOVERY_WINDOW * 1000,
            recovery.pace,
        )


def speaker_of(user: User) -> Speaker:
    return Speaker(id=user.cert_hash or f"session {user.session}", name=user.name)


def _removal(event: events.UserLeft) -> str:
    if event.actor is None:
        return ""
    how = "banned" if event.ban else "kicked"
    return f", {how} by session {event.actor}: {event.reason!r}"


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
    previous: Heard | None = None
    recovery: Recovery | None = None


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


type Session = Callable[[Client], Awaitable[None]]


def _hear(
    voice: Voice, event: events.AudioReceived, speaker: Speaker, clock: Callable[[], float], counted: Counted
) -> list[Received]:
    pcm = voice.decoder.decode(event.opus_data)
    heard = Heard(samples=len(pcm) // 2, at=clock(), frame_number=event.frame_number, last=event.is_terminator)
    stalled = stall(voice.previous, heard)
    following = None if voice.recovery is None or stalled else recovered(voice.recovery, heard)
    if following is None:
        _log_recovery(voice.recovery)
    voice.recovery = following
    carried: list[Received] = []
    if stalled:
        logger.info(
            "audio stalled %.0f ms before frame %d, %d frames skipped",
            stalled.waited * 1000,
            heard.frame_number,
            stalled.frames_skipped,
        )
        carried.append(Stalled(waited=stalled.waited))
        voice.recovery = Recovery.after(heard)
    position = counted.samples + skipped(voice.previous, heard) * BLOCK
    counted.samples = position + heard.samples
    carried.append(Frame(pcm=pcm, at=heard.at, position=position, speaker=speaker))
    if event.is_terminator:
        carried.append(TransmissionEnded(speaker=speaker))
        voice.decoder = opus.Decoder(channels=1)
    voice.previous = heard
    return carried


async def pump(
    client: Client, deliver: Callable[[Received], None], clock: Callable[[], float], counted: Counted
) -> None:
    voices: dict[int, Voice] = {}
    async for event in client.events():
        _report_presence(event)
        match event:
            case events.UserJoined(user=user) if user.session != client.state.session:
                deliver(SpeakerJoined(speaker=speaker_of(user)))
            case events.UserLeft(user=user) if user.session != client.state.session:
                _ = voices.pop(user.session, None)
                deliver(SpeakerLeft(speaker=speaker_of(user)))
            case events.AudioReceived(sender_session=session) if session in client.state.users:
                voice = voices.setdefault(session, Voice())
                speaker = speaker_of(client.state.users[session])
                for each in _hear(voice, event, speaker, clock, counted):
                    deliver(each)
            case _:
                pass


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
    counted: Counted = field(default_factory=Counted)
    connections: Iterator[int] = field(default_factory=count)

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(cancels_echo=False, exact_timing=False, several_speakers=True, overlaps=False)

    async def run(self) -> None:
        await self.connection(self._session)

    async def _session(self, client: Client) -> None:
        if next(self.connections):
            logger.info("reconnected to the transport")
        _ = client.play(Sent(outgoing=self._outgoing, clock=self.clock))
        await self.publish(Ready(brick=self.brick))
        await pump(client, self._deliver, self.clock, self.counted)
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

    def _deliver(self, item: Received) -> None:
        if self.inbox is not None:
            self.inbox.put(item)

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        inbox = Inbox(QUEUE)
        self.carrying, self.inbox = outgoing, inbox
        try:
            while True:
                yield await inbox.next()
        finally:
            self.carrying, self.inbox = None, None

    def discard(self) -> None:
        return None
