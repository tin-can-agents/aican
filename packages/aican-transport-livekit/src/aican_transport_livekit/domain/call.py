from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING, Final

from aican_transport.received import Speaker, SpeakerJoined, SpeakerLeft, Speaking, TransmissionEnded

if TYPE_CHECKING:
    from aican_transport.received import Received

INTERRUPTED: Final = "interrupted"
NOT_ENCRYPTED: Final = "its track is not encrypted"


class Line(Enum):
    NEVER_UP = "never up"
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    line: Line
    proved: frozenset[str]


NOT_YET_CALLED: Final = Call(line=Line.NEVER_UP, proved=frozenset())


@dataclass(frozen=True, slots=True, kw_only=True)
class Track:
    id: str
    speaker: Speaker
    audio: bool
    encrypted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Connected:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Interrupted:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Lost:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Entered:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Gone:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Published:
    track: Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Subscribed:
    track: Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Unsubscribed:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Muted:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Talking:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Decrypted:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Undecryptable:
    speaker: Speaker
    reason: str


type LineEvent = Connected | Interrupted | Lost
type TrackEvent = Published | Subscribed | Unsubscribed | Muted
type PersonEvent = Entered | Gone | Talking | Decrypted | Undecryptable
type Event = LineEvent | TrackEvent | PersonEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class SayReady:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SayFailed:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Deliver:
    item: Received


@dataclass(frozen=True, slots=True, kw_only=True)
class Refuse:
    speaker: Speaker
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Subscribe:
    track: Track


@dataclass(frozen=True, slots=True, kw_only=True)
class Listen:
    track: Track


type Word = SayReady | SayFailed | Deliver | Refuse
type Order = Subscribe | Listen
type Command = Word | Order


def may_send(call: Call) -> bool:
    return call.line is Line.UP


def may_hear(call: Call, speaker: Speaker) -> bool:
    return speaker.id in call.proved


def _up(call: Call) -> tuple[Call, tuple[SayReady, ...]]:
    return replace(call, line=Line.UP), () if call.line is Line.UP else (SayReady(),)


def _down(call: Call, reason: str) -> tuple[Call, tuple[SayFailed, ...]]:
    return replace(call, line=Line.DOWN), () if call.line is Line.DOWN else (SayFailed(reason=reason),)


def lost(call: Call, reason: str) -> tuple[Call, tuple[SayFailed, ...]]:
    return _down(replace(call, proved=frozenset()), reason)


def _believing(call: Call, speaker: Speaker) -> Call:
    return replace(call, proved=call.proved | {speaker.id})


def _doubting(call: Call, speaker: Speaker) -> Call:
    return replace(call, proved=call.proved - {speaker.id})


def _admitted(track: Track, order: Order) -> tuple[Command, ...]:
    if not track.audio:
        return ()
    return (order,) if track.encrypted else (Refuse(speaker=track.speaker, reason=NOT_ENCRYPTED),)


def _if_heard(call: Call, speaker: Speaker, item: Received) -> tuple[Command, ...]:
    return (Deliver(item=item),) if may_hear(call, speaker) else ()


def _line(call: Call, event: LineEvent) -> tuple[Call, tuple[Command, ...]]:
    match event:
        case Connected():
            return _up(call)
        case Interrupted():
            return _down(call, INTERRUPTED)
        case _:
            return lost(call, event.reason)


def _track(call: Call, event: TrackEvent) -> tuple[Call, tuple[Command, ...]]:
    match event:
        case Published(track=track):
            return call, _admitted(track, Subscribe(track=track))
        case Subscribed(track=track):
            return call, _admitted(track, Listen(track=track))
        case Unsubscribed(speaker=speaker):
            return _doubting(call, speaker), _if_heard(call, speaker, TransmissionEnded(speaker=speaker))
        case _:
            return call, _if_heard(call, event.speaker, TransmissionEnded(speaker=event.speaker))


def _person(call: Call, event: PersonEvent) -> tuple[Call, tuple[Command, ...]]:
    match event:
        case Entered(speaker=speaker):
            return call, (Deliver(item=SpeakerJoined(speaker=speaker)),)
        case Gone(speaker=speaker):
            return _doubting(call, speaker), (Deliver(item=SpeakerLeft(speaker=speaker)),)
        case Talking(speaker=speaker):
            return call, _if_heard(call, speaker, Speaking(speaker=speaker))
        case Decrypted(speaker=speaker):
            return _believing(call, speaker), ()
        case _:
            return _doubting(call, event.speaker), (Refuse(speaker=event.speaker, reason=event.reason),)


def step(call: Call, event: Event) -> tuple[Call, tuple[Command, ...]]:
    match event:
        case Connected() | Interrupted() | Lost():
            return _line(call, event)
        case Published() | Subscribed() | Unsubscribed() | Muted():
            return _track(call, event)
        case _:
            return _person(call, event)
