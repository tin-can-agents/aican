from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.hushes import changes

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Mapping

    from aican.features.control.abilities.recognize_orders.domain.ports import Hushing


async def follow_hushes(
    hushes: AsyncIterable[frozenset[str]], hushing: Hushing, channels: Mapping[str, frozenset[str]]
) -> None:
    before: frozenset[str] = frozenset()
    async for now in hushes:
        for change in changes(before, now, channels):
            await hushing.hush(change.aliases, hushed=change.hushed)
        before = now
