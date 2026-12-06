from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.echo_filter_conformance import EchoFilterConformance, taken_for_an_echo, unfilled

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

SCHEMA: Schema = {"properties": {}}


@dataclass
class Remembering:
    heard: set[str] = field(default_factory=set)

    def said(self, sentence: str, _at: float, /) -> None:
        self.heard.add(sentence)

    def echoes(self, words: str, /) -> bool:
        return words in self.heard


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Remembering]:
        yield Remembering()


class TestAnEchoFilterConforms(EchoFilterConformance):
    @pytest.fixture
    def echo_filter_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def echo_filter_section(self) -> Section:
        return {}


def test_words_never_said_and_taken_for_an_echo_are_wrong() -> None:
    assert taken_for_an_echo(Remembering({"go on"}), "go on") == [
        "'go on' is taken for an echo, though it was never said"
    ]


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter()) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
