from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

import anyio
from aican_completion.command_line import WHOLE, located, walk
from aican_completion.probe import Run, probe
from aican_tool_description.commands import Listed, Unlisted
from aican_tool_description.ports import ToolDescription
from aican_tool_description.tools import Publications

from aican_tool_description_cobra.domain.completion import (
    Candidate,
    cobra_argv,
    cobra_candidates,
    command_of,
    speaks_cobra,
)

if TYPE_CHECKING:
    from aican_tool_description.commands import Listing
    from aican_tool_description.tools import Tool

SOURCE: Final = "cobra"


@dataclass(frozen=True, slots=True, kw_only=True)
class Cobra(ToolDescription):
    timeout: float
    depth: int
    largest: int
    run: Run = probe

    @override
    async def publications(self, _tool: Tool, /) -> Publications:
        return Publications(programs={}, documents={})

    @override
    async def commands(self, tool: Tool, /) -> Listing:
        found = located(tool.command, WHOLE)
        if isinstance(found, str):
            return Unlisted(source=SOURCE, reason=found)
        path, content = found
        if not speaks_cobra(content):
            return Unlisted(source=SOURCE, reason="not built with cobra")
        program = str(path)

        async def ask(words: tuple[str, ...]) -> tuple[Candidate, ...] | None:
            answer = None
            with anyio.move_on_after(self.timeout):
                answer = await self.run(cobra_argv(program, words), environment={})
            return None if answer is None else cobra_candidates(answer)

        entries = await walk(ask, depth=self.depth, largest=self.largest)
        if entries is None:
            return Unlisted(source=SOURCE, reason="no completion answer")
        commands = tuple(command_of(program, entry.words, entry.description) for entry in entries)
        return Listed(source=SOURCE, commands=commands, note="")
