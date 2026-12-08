import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Adapter, Section


def context(brick: str) -> Context:
    return Context(brick=brick, clock=time.monotonic, publish=Bus(buffer=1).publish)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def undescribed(adapter: Adapter[object]) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def problems(adapter: Adapter[object], section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


async def cut_short[P](opening: AbstractAsyncContextManager[P], operation: Callable[[P], Awaitable[object]]) -> None:
    async with opening as port:
        with anyio.move_on_after(0):
            _ = await operation(port)


def not_a_probability(values: list[float]) -> list[str]:
    return [f"{value} is not a probability" for value in values if not 0.0 <= value <= 1.0]
