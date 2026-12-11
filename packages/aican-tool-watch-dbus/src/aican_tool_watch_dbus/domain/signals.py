from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable

BUS: Final = "org.freedesktop.DBus"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"


class Signal(Enum):
    OWNER_CHANGED = "owner changed"
    PROPERTIES_CHANGED = "properties changed"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Followed:
    interface: str
    member: str


def signal(sender: str | None, interface: str | None, member: str | None) -> Signal:
    if (sender, interface, member) == (BUS, BUS, "NameOwnerChanged"):
        return Signal.OWNER_CHANGED
    if (interface, member) == (PROPERTIES, "PropertiesChanged"):
        return Signal.PROPERTIES_CHANGED
    return Signal.OTHER


def followed_members(followed: Iterable[Followed], interface: str, changed: Collection[str]) -> tuple[str, ...]:
    return tuple(
        each.member for each in dict.fromkeys(followed) if each.interface == interface and each.member in changed
    )
