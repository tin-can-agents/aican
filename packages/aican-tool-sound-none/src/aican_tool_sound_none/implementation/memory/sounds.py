from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from aican_tool_sound.ports import ToolSound

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_tool_sound.entries import Entry


@dataclass(frozen=True, slots=True)
class Sounds(ToolSound):
    chunks: tuple[bytes, ...] = ()

    @override
    async def heard(self, _entry: Entry, /) -> AsyncGenerator[bytes]:
        for chunk in self.chunks:
            yield chunk
