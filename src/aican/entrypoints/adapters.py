from typing import TYPE_CHECKING, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aican_kernel.adapter import Publish, Section

    from aican.configuration.settings import AdaptedSection, TabledSection


def adapter_named[A](find: Callable[[str], A | Unknown | Unfit], name: str, step: str) -> A:
    match find(name):
        case Unknown() | Unfit():
            message = f"the {step} {name} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def adapter_of[A](find: Callable[[str], A | Unknown | Unfit], settings: AdaptedSection, step: str) -> A:
    return adapter_named(find, settings.adapter, step)


def table_of(settings: TabledSection, adapter: str) -> Mapping[str, object]:
    return cast("Mapping[str, object]", settings.tables().get(adapter, {}))


def section_of(settings: AdaptedSection) -> Mapping[str, object]:
    return table_of(settings, settings.adapter)


def running_table(current: Callable[[], TabledSection], adapter: str) -> Callable[[], Section]:
    return lambda: table_of(current(), adapter)


def context_of(brick: str, publish: Publish, section: Callable[[], Section]) -> Context:
    return Context(brick=brick, clock=anyio.current_time, publish=publish, section=section)


def tables_changed(before: AdaptedSection, after: AdaptedSection) -> bool:
    return (before.adapter, before.tables()) != (after.adapter, after.tables())
