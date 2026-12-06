from typing import TYPE_CHECKING, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aican_kernel.adapter import Publish

    from aican.configuration.settings import AdaptedSection


def adapter_of[A](find: Callable[[str], A | Unknown | Unfit], settings: AdaptedSection, step: str) -> A:
    match find(settings.adapter):
        case Unknown() | Unfit():
            message = f"the {step} {settings.adapter} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: AdaptedSection) -> Mapping[str, object]:
    return cast("Mapping[str, object]", settings.tables().get(settings.adapter, {}))


def context_of(brick: str, publish: Publish) -> Context:
    return Context(brick=brick, clock=anyio.current_time, publish=publish)
