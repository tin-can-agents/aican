import logging
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown
from aican_tool_sound.discovery import tool_sound_adapter

from aican.entrypoints.lifecycle import published

if TYPE_CHECKING:
    from collections.abc import Mapping
    from contextlib import AsyncExitStack

    from aican_kernel.adapter import Publish
    from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

    from aican.configuration.settings import ToolSoundSettings

TOOL_SOUND: Final = "tool_sound"

logger = logging.getLogger(__name__)


def adapter_of(settings: ToolSoundSettings) -> ToolSoundAdapter:
    match tool_sound_adapter(settings.adapter):
        case Unknown() | Unfit():
            message = f"the tool sound {settings.adapter} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: ToolSoundSettings) -> Mapping[str, object]:
    return cast("Mapping[str, object]", settings.tables().get(settings.adapter, {}))


def sound_output(settings: ToolSoundSettings) -> str | None:
    return adapter_of(settings).output(section_of(settings))


async def entered(stack: AsyncExitStack, settings: ToolSoundSettings, publish: Publish) -> ToolSound | None:
    context = Context(brick=TOOL_SOUND, clock=anyio.current_time, publish=publish)
    opening = adapter_of(settings).opened(section_of(settings), context)
    try:
        return await stack.enter_async_context(published(TOOL_SOUND, opening, publish))
    except OSError as error:
        logger.warning("the tools' sound cannot be captured: %s", error)
        return None
