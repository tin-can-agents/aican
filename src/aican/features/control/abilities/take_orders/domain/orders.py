from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

if TYPE_CHECKING:
    from collections.abc import Mapping

LONGEST_SENTENCE: Final = 300


@dataclass(frozen=True, slots=True, kw_only=True)
class Terms:
    expires_after: float
    uninterruptible_for: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    sentence: str
    kind: str
    terms: Terms


@dataclass(frozen=True, slots=True, kw_only=True)
class UnknownKind:
    kind: str
    known: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NothingToSay:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TooLong:
    length: int
    longest: int


type Refusal = UnknownKind | NothingToSay | TooLong


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    name: str
    reason: str


def notification_of(sentence: str, kind: str, terms: Mapping[str, Terms]) -> Notification | Refusal:
    said = " ".join(sentence.split())
    if kind not in terms:
        return UnknownKind(kind=kind, known=tuple(sorted(terms)))
    if not said:
        return NothingToSay()
    if len(said) > LONGEST_SENTENCE:
        return TooLong(length=len(said), longest=LONGEST_SENTENCE)
    return Notification(sentence=said, kind=kind, terms=terms[kind])


def reason(refusal: Refusal) -> str:
    match refusal:
        case UnknownKind(kind=kind, known=known):
            return f"unknown kind {kind!r}: the kinds are {', '.join(known)}"
        case NothingToSay():
            return "the sentence says nothing"
        case TooLong(length=length, longest=longest):
            return f"the sentence holds {length} characters, at most {longest}"
        case _:
            assert_never(refusal)


def refused(refusal: Refusal) -> Refused:
    return Refused(name=type(refusal).__name__, reason=reason(refusal))
