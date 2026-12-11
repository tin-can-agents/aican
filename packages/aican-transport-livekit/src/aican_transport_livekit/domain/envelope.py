from dataclasses import dataclass
from typing import Final

from aican_transport_livekit.domain.suite import NoCommonSuite, Suite, Suites, chosen

ATTRIBUTE: Final = "aican.call_key"


@dataclass(frozen=True, slots=True, kw_only=True)
class Phone:
    id: str
    name: str
    public_key: bytes
    suites: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Join:
    call: str
    room: str
    at: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Sealing:
    version: int
    suite: Suite
    phone: Phone
    join: Join


@dataclass(frozen=True, slots=True, kw_only=True)
class LeftOut:
    phone: Phone


def sealing(suites: Suites, phone: Phone, join: Join) -> Sealing | LeftOut:
    match chosen(suites, phone.suites):
        case NoCommonSuite():
            return LeftOut(phone=phone)
        case choice:
            return Sealing(version=choice.version, suite=choice.suite, phone=phone, join=join)


def attribute(each: Sealing) -> str:
    return f"{ATTRIBUTE}.{each.version}.{each.phone.id}"


def info(each: Sealing) -> bytes:
    return f"{ATTRIBUTE} {each.version}\n{each.phone.id}\n{each.join.call}\n{each.join.room}".encode()


def statement(each: Sealing, sealed: str) -> dict[str, object]:
    return {
        "aud": each.phone.id,
        "room": each.join.room,
        "suite": each.version,
        "jti": each.join.call,
        "iat": each.join.at,
        "key": sealed,
    }
