from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.tool_call_conformance import ToolCallConformance, unfilled, unrefused
from aican_tool_call.ports import Done, Failed, Method, Outcome, Property, ToolCalls


class Nobody:
    async def call(self, method: Method, _values: tuple[object, ...], /) -> Outcome:
        return Failed(reason=method.destination)

    async def read(self, read: Property, /) -> Outcome:
        return Failed(reason=read.destination)

    async def write(self, written: Property, _value: object, /) -> Outcome:
        return Failed(reason=written.destination)


class NobodyAdapter:
    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolCalls]:
        yield Nobody()


class TestToolCallsConform(ToolCallConformance):
    @pytest.fixture
    def tool_call_adapter(self) -> NobodyAdapter:
        return NobodyAdapter()

    @pytest.fixture
    def tool_call_section(self) -> Section:
        return {}


def test_an_object_that_is_no_adapter_is_found() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


def test_a_call_told_as_done_to_nobody_is_found() -> None:
    assert unrefused((Done(value=None),)) == [
        "a call to an application that is not there is not told as failed: Done(value=None)"
    ]
