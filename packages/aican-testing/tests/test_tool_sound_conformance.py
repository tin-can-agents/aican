from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Category, Problem
from aican_testing.tool_sound_conformance import (
    ToolSoundConformance,
    broken,
    heard,
    late,
    nothing_wrong,
    outputs_of,
    problems,
    shared,
    undescribed,
    unnamed,
)
from aican_tool_sound.entries import Entry
from aican_tool_sound.ports import ToolSound

pytestmark = pytest.mark.anyio

SCHEMA: Schema = {"properties": {"sink": {"description": "The output."}}}
UNDESCRIBED: Schema = {"properties": {"sink": {"description": "The output."}, "latency": {}}}


class Scripted:
    def __init__(self, chunks: tuple[bytes, ...]) -> None:
        self._chunks: tuple[bytes, ...] = chunks
        self._closed: bool = False

    async def heard(self, _entry: Entry, /) -> AsyncGenerator[bytes]:
        for chunk in () if self._closed else self._chunks:
            yield chunk

    def close(self) -> None:
        self._closed = True


class ScriptedAdapter:
    def __init__(self, *chunks: bytes, schema: Schema = SCHEMA, troubles: tuple[Problem, ...] = ()) -> None:
        self._chunks: tuple[bytes, ...] = chunks
        self._schema: Schema = schema
        self._troubles: tuple[Problem, ...] = troubles

    @property
    def schema(self) -> Schema:
        return self._schema

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return list(self._troubles)

    def output(self, _section: Section, entry: Entry, /) -> str | None:
        return f"scripted.{entry.value}"

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolSound]:
        sound = Scripted(self._chunks)
        try:
            yield sound
        finally:
            sound.close()


class TestAToolSoundConforms(ToolSoundConformance):
    @pytest.fixture
    def tool_sound_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter(b"\x01\x00", b"\x02\x00")

    @pytest.fixture
    def tool_sound_section(self) -> Section:
        return {}


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_setting_without_a_description_is_wrong() -> None:
    assert undescribed(ScriptedAdapter(schema=UNDESCRIBED)) == ["the setting latency has no description"]


def test_an_adapter_without_properties_has_no_setting_to_describe() -> None:
    assert undescribed(ScriptedAdapter(schema={})) == []


def test_the_problems_of_a_section_are_told_with_their_category_and_detail() -> None:
    troubled = ScriptedAdapter(troubles=(Problem(category=Category.FATAL, message="no pw-record", detail="program"),))
    assert problems(troubled, {}) == ["fatal: no pw-record (program)"]


def test_a_chunk_that_is_not_whole_samples_or_is_empty_is_wrong() -> None:
    assert broken([b"\x01\x00", b"\x01", b""]) == ["1 bytes are not whole samples", "0 bytes are not whole samples"]


def test_a_chunk_heard_after_the_adapter_closed_is_wrong() -> None:
    assert (late([]), late([b"\x01\x00"])) == ([], ["1 chunks heard after the adapter closed"])


def test_an_output_named_by_an_empty_string_is_wrong() -> None:
    assert (unnamed(Entry.ALARM, None), unnamed(Entry.ALARM, "aican"), unnamed(Entry.ALARM, "")) == (
        [],
        [],
        ["the output of the alarm is named by an empty string"],
    )


def test_two_entries_pointed_at_one_output_are_wrong() -> None:
    outputs = {Entry.PROGRAMS: "aican", Entry.ALARM: "aican", Entry.NOTIFICATION: None}
    assert shared(outputs) == ["two entries share the output aican"]


def test_entries_without_an_output_share_nothing() -> None:
    assert shared(dict.fromkeys(Entry)) == []


def test_the_outputs_of_an_adapter_are_given_for_each_entry() -> None:
    assert outputs_of(ScriptedAdapter(), {}) == {
        Entry.PROGRAMS: "scripted.programs",
        Entry.ALARM: "scripted.alarm",
        Entry.NOTIFICATION: "scripted.notification",
    }


async def test_at_most_a_few_chunks_are_heard() -> None:
    chunks = [bytes([number, 0]) for number in range(10)]
    assert await heard(ScriptedAdapter(*chunks), {}, Entry.PROGRAMS) == chunks[:4]
