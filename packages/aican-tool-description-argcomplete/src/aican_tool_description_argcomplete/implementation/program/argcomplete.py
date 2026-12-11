import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, override

import anyio
from aican_completion.command_line import located, walk
from aican_completion.probe import probe
from aican_tool_description.commands import Listed, Unlisted
from aican_tool_description.ports import ToolDescription
from aican_tool_description.tools import Publications

from aican_tool_description_argcomplete.domain.completion import (
    ARGCOMPLETE_HEAD,
    Candidate,
    argcomplete_candidates,
    argcomplete_environment,
    argcomplete_line,
    argcomplete_marked,
    command_of,
    console_script_module,
    module_files,
    python_interpreter,
)

if TYPE_CHECKING:
    from aican_tool_description.commands import Listing
    from aican_tool_description.tools import Tool

SOURCE: Final = "argcomplete"
LARGEST_SCRIPT: Final = 1 << 16
SITES: Final = ("lib/python3*/site-packages", "lib/python3/dist-packages")


def _head(path: Path) -> bytes:
    with path.open("rb") as file:
        return file.read(ARGCOMPLETE_HEAD)


def _module_marked(interpreter: str, script: bytes) -> bool:
    module = console_script_module(script.decode(errors="replace"))
    if module is None:
        return False
    prefix = Path(interpreter).parent.parent
    candidates = (
        site / name for pattern in SITES for site in sorted(prefix.glob(pattern)) for name in module_files(module)
    )
    return any(candidate.is_file() and argcomplete_marked(_head(candidate)) for candidate in candidates)


def _refusal(script: bytes) -> str | None:
    interpreter = python_interpreter(script)
    if interpreter is None:
        return "not a python script"
    if not (argcomplete_marked(script) or _module_marked(interpreter, script)):
        return "not marked for argcomplete"
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Argcomplete(ToolDescription):
    timeout: float
    depth: int
    largest: int

    @override
    async def publications(self, _tool: Tool, /) -> Publications:
        return Publications(programs={}, documents={})

    @override
    async def commands(self, tool: Tool, /) -> Listing:
        found = located(tool.command, LARGEST_SCRIPT)
        if isinstance(found, str):
            return Unlisted(source=SOURCE, reason=found)
        path, script = found
        refusal = _refusal(script)
        if refusal is not None:
            return Unlisted(source=SOURCE, reason=refusal)
        program = str(path)

        async def ask(words: tuple[str, ...]) -> tuple[Candidate, ...] | None:
            with tempfile.TemporaryDirectory(prefix="aican-argcomplete-") as directory:
                output = Path(directory) / "answer"
                environment = argcomplete_environment(argcomplete_line(path.name, words), str(output))
                answer = None
                with anyio.move_on_after(self.timeout):
                    answer = await probe([program], environment=environment)
                if answer is None or not output.is_file():
                    return None
                return argcomplete_candidates(output.read_text(encoding="utf-8", errors="replace"))

        entries = await walk(ask, depth=self.depth, largest=self.largest)
        if entries is None:
            return Unlisted(source=SOURCE, reason="no completion answer")
        commands = tuple(command_of(program, entry.words, entry.description) for entry in entries)
        return Listed(source=SOURCE, commands=commands, note="")
