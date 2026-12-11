from enum import Enum
from typing import Final

NAME: Final = "io.github.tin_can_agents.Aican"
PATH: Final = "/io/github/tin_can_agents/Aican"
INTERFACE: Final = NAME
INTROSPECTABLE: Final = "org.freedesktop.DBus.Introspectable"


class Order(Enum):
    CUT = "cut"
    ANNOUNCE = "announce"
    RESUME = "resume"
    DESCRIBE = "describe"
    UNKNOWN = "unknown"


ORDERS: Final[dict[tuple[str | None, str | None, str], Order]] = {
    (INTERFACE, "Cut", ""): Order.CUT,
    (INTERFACE, "Announce", "ss"): Order.ANNOUNCE,
    (INTERFACE, "Resume", ""): Order.RESUME,
    (INTROSPECTABLE, "Introspect", ""): Order.DESCRIBE,
}


def order_of(interface: str | None, member: str | None, signature: str) -> Order | None:
    return ORDERS.get((interface, member, signature), Order.UNKNOWN if interface == INTERFACE else None)


def error_name(refusal: str) -> str:
    return f"{NAME}.Error.{refusal}"
