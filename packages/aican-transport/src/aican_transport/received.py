from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Speaker:
    id: str
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Frame:
    pcm: bytes
    at: float
    position: int
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class TransmissionEnded:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Speaking:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeakerJoined:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeakerLeft:
    speaker: Speaker


@dataclass(frozen=True, slots=True, kw_only=True)
class Written:
    speaker: Speaker
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Stalled:
    waited: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Overrun:
    dropped: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Underrun:
    missed: int


type Received = (
    Frame | TransmissionEnded | Speaking | SpeakerJoined | SpeakerLeft | Written | Stalled | Overrun | Underrun
)
