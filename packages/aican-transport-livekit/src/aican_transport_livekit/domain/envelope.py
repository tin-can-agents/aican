from dataclasses import dataclass
from typing import Final

from aican_transport_livekit.domain.suite import Chosen, NoCommonSuite, Suite, Suites, chosen

ATTRIBUTE: Final = "aican.call_key"


@dataclass(frozen=True, slots=True, kw_only=True)
class Phone:
    id: str
    name: str
    public_key: bytes
    suites: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Sealing:
    suite: Suite
    public_key: bytes
    info: bytes
    attribute: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LeftOut:
    phone: Phone


def _info(version: int, phone: Phone, room: str) -> bytes:
    return f"{ATTRIBUTE} {version}\n{phone.id}\n{room}".encode()


def _sealing(choice: Chosen, phone: Phone, room: str) -> Sealing:
    return Sealing(
        suite=choice.suite,
        public_key=phone.public_key,
        info=_info(choice.version, phone, room),
        attribute=f"{ATTRIBUTE}.{choice.version}.{phone.id}",
    )


def sealing(suites: Suites, phone: Phone, room: str) -> Sealing | LeftOut:
    match chosen(suites, phone.suites):
        case NoCommonSuite():
            return LeftOut(phone=phone)
        case choice:
            return _sealing(choice, phone, room)
