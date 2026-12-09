from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.recognize_orders.implementation.follow_hushes import follow_hushes

pytestmark = pytest.mark.anyio

CHANNELS: Final = {"programs": frozenset({"Player"}), "alarm": frozenset({"Clock"})}


@dataclass
class RecordedHushing:
    told: list[tuple[frozenset[str], bool]] = field(default_factory=list[tuple[frozenset[str], bool]])

    async def hush(self, aliases: frozenset[str], *, hushed: bool) -> None:
        self.told.append((aliases, hushed))


async def told(*hushes: frozenset[str]) -> AsyncGenerator[frozenset[str]]:
    for hushed in hushes:
        yield hushed


async def followed(*hushes: frozenset[str]) -> list[tuple[frozenset[str], bool]]:
    hushing = RecordedHushing()
    await follow_hushes(told(*hushes), hushing, CHANNELS)
    return hushing.told


async def test_a_hushed_channel_hushes_its_tools() -> None:
    assert await followed(frozenset({"programs"})) == [(frozenset({"Player"}), True)]


async def test_a_channel_heard_again_brings_its_tools_back() -> None:
    assert await followed(frozenset({"programs"}), frozenset()) == [
        (frozenset({"Player"}), True),
        (frozenset({"Player"}), False),
    ]


async def test_a_channel_still_hushed_is_not_hushed_twice() -> None:
    assert await followed(frozenset({"programs"}), frozenset({"programs", "alarm"})) == [
        (frozenset({"Player"}), True),
        (frozenset({"Clock"}), True),
    ]
