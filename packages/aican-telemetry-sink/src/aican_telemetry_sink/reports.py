from dataclasses import dataclass

type Attribute = str | int | float | bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Span:
    name: str
    start: float
    end: float
    attributes: tuple[tuple[str, Attribute], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishedTurn:
    start: float
    end: float
    steps: tuple[Span, ...]
    interrupted: bool
    response: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Counted:
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Understood:
    route: str | None
    ranking: tuple[tuple[str, float], ...]
    fallback: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Forwarded:
    text: str
    interrupted: bool
    understood: Understood
    acknowledgement: str | None
    voice_end: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledged:
    sentence: str
    words: str
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AcknowledgementChosen:
    words: str
    sentence: str | None
    source: str
    reason: str | None
    phrasing: float | None
    voicing: float | None
    waited: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioStalled:
    waited: float


type Report = FinishedTurn | Counted | Forwarded | Acknowledged | AcknowledgementChosen | AudioStalled
