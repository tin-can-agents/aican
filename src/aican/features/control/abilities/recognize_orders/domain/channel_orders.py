from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.direct_orders import OnChannel, Unnamed
from aican.features.control.abilities.recognize_orders.domain.hushes import on_channel
from aican.features.control.abilities.recognize_orders.domain.standards import Aim, aim_of
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Aimed,
    Unaimed,
    aimed_as,
    remembered_as,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire
    from aican.features.control.abilities.recognize_orders.domain.standards import Standards
    from aican.features.control.domain.running import Running


def channel_aim(intent: str, standards: Standards) -> Aim:
    aim = aim_of(standards, intent)
    return Aim.EVERY_ACTIVE if aim is Aim.NAMED else aim


def aimed_on_channel(
    order: OnChannel,
    running: tuple[Running, ...],
    paused: frozenset[str],
    repertoire: Repertoire,
    channels: Mapping[str, frozenset[str]],
) -> Aimed | Unaimed:
    aliases = channels.get(order.channel)
    if not aliases:
        return Unaimed(intent=order.intent, reason=f"no tool is declared on the {order.channel} channel")
    unnamed = Unnamed(intent=order.intent, slots=order.slots)
    aim = channel_aim(order.intent, repertoire.standards)
    return aimed_as(unnamed, aim, on_channel(running, aliases), paused, repertoire)


def remembered_on_channel(
    order: OnChannel, paused: frozenset[str], done: frozenset[str], standards: Standards
) -> frozenset[str]:
    return remembered_as(channel_aim(order.intent, standards), paused, done)
