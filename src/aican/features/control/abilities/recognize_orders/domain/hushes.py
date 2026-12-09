from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican.features.control.abilities.recognize_orders.domain.direct_orders import Unnamed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.domain.running import Running

HUSH: Final = Unnamed(intent="HassMediaPause", slots=())
UNHUSH: Final = Unnamed(intent="HassMediaUnpause", slots=())


@dataclass(frozen=True, slots=True, kw_only=True)
class Hush:
    aliases: frozenset[str]
    hushed: bool


def on_channel(running: tuple[Running, ...], aliases: frozenset[str]) -> tuple[Running, ...]:
    return tuple(each for each in running if each.alias in aliases)


def changes(before: frozenset[str], now: frozenset[str], channels: Mapping[str, frozenset[str]]) -> tuple[Hush, ...]:
    return tuple(
        Hush(aliases=channels[channel], hushed=channel in now)
        for channel in sorted(before ^ now)
        if channel in channels
    )
