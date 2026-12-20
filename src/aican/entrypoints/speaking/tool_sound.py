import logging
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown
from aican_tool_sound.discovery import tool_sound_adapter
from aican_tool_sound.entries import Entry

from aican.entrypoints.lifecycle import published
from aican.features.speaking.abilities.mix.domain.channels import Kind

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping, Sequence
    from contextlib import AsyncExitStack

    from aican_kernel.adapter import Publish
    from aican_tool_sound.ports import ToolSound, ToolSoundAdapter

    from aican.configuration.settings import ToolSettings, ToolSoundSettings

TOOL_SOUND: Final = "tool_sound"
KINDS: Final[Mapping[Entry, Kind]] = {
    Entry.PROGRAMS: Kind.PROGRAMS,
    Entry.ALARM: Kind.ALARM,
    Entry.NOTIFICATION: Kind.NOTIFICATION,
}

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


def sound_output(settings: ToolSoundSettings, entry: Entry) -> str | None:
    return adapter_of(settings).output(section_of(settings), entry)


def entry_of(tools: Sequence[ToolSettings], alias: str) -> Entry:
    return next(Entry(tool.channel) for tool in tools if tool.alias == alias)


def channel_aliases(tools: Sequence[ToolSettings]) -> dict[str, frozenset[str]]:
    return {
        channel: frozenset(tool.alias for tool in tools if tool.channel == channel)
        for channel in dict.fromkeys(tool.channel for tool in tools)
    }


def entries(tools: Sequence[ToolSettings]) -> tuple[Entry, ...]:
    declared = {Entry.PROGRAMS} | {Entry(tool.channel) for tool in tools}
    return tuple(entry for entry in Entry if entry in declared)


@dataclass(frozen=True, slots=True, kw_only=True)
class EntrySound:
    sound: ToolSound
    entry: Entry

    def heard(self) -> AsyncGenerator[bytes]:
        return self.sound.heard(self.entry)


async def entered(stack: AsyncExitStack, settings: ToolSoundSettings, publish: Publish) -> ToolSound | None:
    context = Context(
        brick=TOOL_SOUND, clock=anyio.current_time, publish=publish, section=partial(section_of, settings)
    )
    opening = adapter_of(settings).opened(section_of(settings), context)
    try:
        return await stack.enter_async_context(published(TOOL_SOUND, opening, publish))
    except OSError as error:
        logger.warning("the tools' sound cannot be captured: %s", error)
        return None
