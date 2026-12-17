from enum import Enum
from typing import Final, assert_never

from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice

NAME: Final = "io.github.tin_can_agents.Aican"
PATH: Final = "/io/github/tin_can_agents/Aican"
INTERFACE: Final = NAME
INTROSPECTABLE: Final = "org.freedesktop.DBus.Introspectable"


class Order(Enum):
    CUT = "cut"
    PAUSE = "pause"
    RESUME = "resume"
    ANNOUNCE = "announce"
    CHOOSE_TRANSPORT = "choose_transport"
    DESCRIBE = "describe"
    UNKNOWN = "unknown"


ORDERS: Final[dict[tuple[str | None, str | None, str], Order]] = {
    (INTERFACE, "Cut", ""): Order.CUT,
    (INTERFACE, "Pause", ""): Order.PAUSE,
    (INTERFACE, "Resume", ""): Order.RESUME,
    (INTERFACE, "Announce", "ss"): Order.ANNOUNCE,
    (INTERFACE, "ChooseTransport", "s"): Order.CHOOSE_TRANSPORT,
    (INTROSPECTABLE, "Introspect", ""): Order.DESCRIBE,
}


def order_of(interface: str | None, member: str | None, signature: str) -> Order | None:
    return ORDERS.get((interface, member, signature), Order.UNKNOWN if interface == INTERFACE else None)


def error_name(refusal: str) -> str:
    return f"{NAME}.Error.{refusal}"


type Answer = tuple[str, str, str, list[str]]


class Outcome(Enum):
    SWITCHED = "switched"
    ALREADY_ON = "already_on"
    KEPT = "kept"
    DISALLOWED = "disallowed"


def answer_of(choice: TransportChoice) -> Answer:
    match choice:
        case SwitchedTo(transport=transport):
            return (Outcome.SWITCHED.value, transport, "", [])
        case AlreadyOn(transport=transport):
            return (Outcome.ALREADY_ON.value, transport, "", [])
        case KeptOn(transport=transport, reason=reason):
            return (Outcome.KEPT.value, transport, reason, [])
        case Disallowed(transport=transport, allowed=allowed):
            return (Outcome.DISALLOWED.value, transport, "", list(allowed))
        case _:
            assert_never(choice)


def choice_of(answer: Answer) -> TransportChoice:
    outcome, transport, reason, allowed = answer
    match outcome:
        case Outcome.SWITCHED.value:
            return SwitchedTo(transport=transport)
        case Outcome.ALREADY_ON.value:
            return AlreadyOn(transport=transport)
        case Outcome.KEPT.value:
            return KeptOn(transport=transport, reason=reason)
        case Outcome.DISALLOWED.value:
            return Disallowed(transport=transport, allowed=tuple(allowed))
        case _:
            return KeptOn(
                transport=transport, reason=f"the bridge answered an outcome this program does not know: {outcome}"
            )
