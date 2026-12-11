from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_description_conformance import (
    ToolDescriptionConformance,
    claimed,
    keyless,
    published,
    sourceless,
    taken,
    unfilled,
)
from aican_tool_description.commands import Listed, Listing, Unlisted
from aican_tool_description.ports import Keys, Misdeclared, ToolDescription
from aican_tool_description.tools import Access, Presented, Publications, ServedByTheBridge, Tool, Unreadable


class Mute:
    async def commands(self, tool: Tool, /) -> Listing:
        return Unlisted(source="mute", reason=tool.alias)

    async def publications(self, _tool: Tool, /) -> Publications | Unreadable:
        return Publications(programs={}, documents={})


@dataclass(frozen=True, slots=True, kw_only=True)
class MuteAdapter:
    tool_schema: Schema
    reading: bool

    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    def declared(self, keys: Keys, /) -> Keys | Misdeclared:
        return keys if self.reading else Misdeclared(problems=())

    def presented(self, _tool: Tool, /) -> Presented | None:
        return Presented(ways=(), drawing=None) if self.reading else None

    def access(self, _tool: Tool, /) -> Access | None:
        return ServedByTheBridge(variables=()) if self.reading else None

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolDescription]:
        yield Mute()


CONFORMING: Final = MuteAdapter(tool_schema={"properties": {}}, reading=False)
CLAIMING: Final = MuteAdapter(tool_schema={}, reading=True)


class TestAMuteDescriptionConforms(ToolDescriptionConformance):
    @pytest.fixture
    def tool_description_adapter(self) -> MuteAdapter:
        return CONFORMING

    @pytest.fixture
    def tool_description_section(self) -> Section:
        return {}


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_an_adapter_that_does_not_say_its_keys_is_found() -> None:
    assert keyless(CLAIMING) == ["the adapter does not say which keys of a tool it reads"]


def test_an_adapter_that_takes_any_key_is_found() -> None:
    assert taken(CLAIMING) == ["a key the adapter does not read is taken"]


def test_an_adapter_that_claims_any_tool_is_found() -> None:
    assert claimed(CLAIMING) == [
        "a tool the adapter does not read is presented",
        "a tool the adapter does not read is reached",
    ]


def test_a_listing_without_its_source_is_found() -> None:
    assert sourceless(Listed(source="", commands=(), note="")) == ["a listing does not say its source"]


def test_a_tool_that_publishes_to_an_adapter_that_does_not_read_it_is_found() -> None:
    assert published(Publications(programs={"a": "b"}, documents={})) == [
        "a tool the adapter does not read publishes a"
    ]


def test_publications_that_cannot_be_read_are_found() -> None:
    assert published(Unreadable(reason="refused")) == [
        "what a tool the adapter does not read publishes cannot be read: refused"
    ]
