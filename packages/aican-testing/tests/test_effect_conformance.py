from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING

import pytest
from aican_effect.ports import Effect, Effects
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.effect_conformance import EffectConformance, inconsistent, unfilled, unnamed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Iterator

SCHEMA: Schema = {"properties": {}}


@dataclass(frozen=True, slots=True, kw_only=True)
class Scripted:
    fingerprint: str = "scripted"
    tail: bytes = b""

    def started(self) -> Effect:
        return self

    def push(self, pcm: bytes, /) -> bytes:
        return pcm

    def end(self) -> bytes:
        return self.tail

    def whole(self, pcm: bytes, /) -> bytes:
        return pcm


@dataclass(frozen=True, slots=True, kw_only=True)
class Changing:
    fingerprint: str = "changing"
    heard: Iterator[int] = field(default_factory=count)

    def started(self) -> Effect:
        return Scripted()

    def whole(self, pcm: bytes, /) -> bytes:
        return pcm + bytes(2 * next(self.heard))


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return SCHEMA

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Effects]:
        yield Scripted()


class TestAnEffectConforms(EffectConformance):
    @pytest.fixture
    def effect_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def effect_section(self) -> Section:
        return {}


def test_effects_that_give_whole_samples_are_right() -> None:
    assert inconsistent(Scripted()) == []


def test_effects_that_cut_a_sample_are_wrong() -> None:
    assert inconsistent(Scripted(tail=b"-")) == ["a sample is cut"]


def test_effects_that_give_another_sound_each_time_are_wrong() -> None:
    assert inconsistent(Changing()) == ["the same sound gives another one"]


def test_effects_under_two_names_are_wrong() -> None:
    assert unnamed(Scripted(), Scripted(fingerprint="other")) == ["the same section has two fingerprints"]


def test_an_adapter_that_fills_the_port_is_right() -> None:
    assert unfilled(ScriptedAdapter()) == []


def test_an_object_that_does_not_fill_the_port_is_wrong() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]
