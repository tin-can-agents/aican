import time
from collections.abc import Mapping
from contextlib import aclosing
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_tool_sound.audio import WIDTH
from aican_tool_sound.entries import Entry

if TYPE_CHECKING:
    from aican_tool_sound.ports import ToolSoundAdapter

LISTENING: Final = 1.0
CHUNKS: Final = 4


def context(section: Section) -> Context:
    return Context(brick="tool_sound", clock=time.monotonic, publish=Bus(buffer=1).publish, section=lambda: section)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


async def heard(adapter: ToolSoundAdapter, section: Section, entry: Entry) -> list[bytes]:
    chunks: list[bytes] = []
    async with adapter.opened(section, context(section)) as sound:
        with anyio.move_on_after(LISTENING):
            async with aclosing(sound.heard(entry)) as stream:
                async for chunk in stream:
                    chunks.append(chunk)
                    if len(chunks) == CHUNKS:
                        break
    return chunks


def undescribed(adapter: ToolSoundAdapter) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def problems(adapter: ToolSoundAdapter, section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


def broken(chunks: list[bytes]) -> list[str]:
    return [f"{len(chunk)} bytes are not whole samples" for chunk in chunks if not chunk or len(chunk) % WIDTH]


def late(chunks: list[bytes]) -> list[str]:
    return [f"{len(chunks)} chunks heard after the adapter closed"] if chunks else []


def unnamed(entry: Entry, output: str | None) -> list[str]:
    return [] if output is None or output else [f"the output of the {entry.value} is named by an empty string"]


def shared(outputs: Mapping[Entry, str | None]) -> list[str]:
    named = [output for output in outputs.values() if output is not None]
    return [f"two entries share the output {output}" for output in sorted(set(named)) if named.count(output) > 1]


def outputs_of(adapter: ToolSoundAdapter, section: Section) -> Mapping[Entry, str | None]:
    return {entry: adapter.output(section, entry) for entry in Entry}


class ToolSoundConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, tool_sound_adapter: ToolSoundAdapter) -> None:
        nothing_wrong(undescribed(tool_sound_adapter))

    def test_the_settings_given_raise_no_problem(
        self, tool_sound_adapter: ToolSoundAdapter, tool_sound_section: Section
    ) -> None:
        nothing_wrong(problems(tool_sound_adapter, tool_sound_section))

    @pytest.mark.parametrize("entry", Entry)
    def test_the_output_programs_are_pointed_at_is_named_or_absent(
        self, tool_sound_adapter: ToolSoundAdapter, tool_sound_section: Section, entry: Entry
    ) -> None:
        nothing_wrong(unnamed(entry, tool_sound_adapter.output(tool_sound_section, entry)))

    def test_each_entry_has_an_output_of_its_own(
        self, tool_sound_adapter: ToolSoundAdapter, tool_sound_section: Section
    ) -> None:
        nothing_wrong(shared(outputs_of(tool_sound_adapter, tool_sound_section)))

    @pytest.mark.parametrize("entry", Entry)
    async def test_each_chunk_heard_is_whole_samples(
        self, tool_sound_adapter: ToolSoundAdapter, tool_sound_section: Section, entry: Entry
    ) -> None:
        nothing_wrong(broken(await heard(tool_sound_adapter, tool_sound_section, entry)))

    @pytest.mark.parametrize("entry", Entry)
    async def test_nothing_is_heard_once_the_adapter_is_closed(
        self, tool_sound_adapter: ToolSoundAdapter, tool_sound_section: Section, entry: Entry
    ) -> None:
        async with tool_sound_adapter.opened(tool_sound_section, context(tool_sound_section)) as sound:
            stream = sound.heard(entry)
        with anyio.fail_after(LISTENING):
            nothing_wrong(late([chunk async for chunk in stream]))
