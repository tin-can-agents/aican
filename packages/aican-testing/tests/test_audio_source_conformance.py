from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override

import pytest
from aican_audio_source.audio import Audio, AudioRefused, AudioUnreadable
from aican_audio_source.ports import AudioSource
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Category, Problem
from aican_testing.audio_source_conformance import (
    AudioSourceConformance,
    found,
    nothing_wrong,
    picked,
    problems,
    undescribed,
    unplaced,
)

pytestmark = pytest.mark.anyio

SCHEMA: Schema = {"properties": {"path": {"description": "The file."}}}
UNDESCRIBED: Schema = {"properties": {"path": {"description": "The file."}, "loop": {}}}


class Scripted:
    def __init__(self, *frames: bytes | AudioUnreadable, refusing: bool = False, finding: bool = False) -> None:
        self._frames: tuple[bytes | AudioUnreadable, ...] = frames
        self._refusing: bool = refusing
        self._finding: bool = finding

    def pick(self) -> Audio | AudioRefused:
        if self._refusing:
            return AudioRefused(reason="nothing to play")
        return Audio(name="scripted", frames=iter(self._frames), live=False)

    def find(self, _asked: str, /) -> Audio | AudioRefused:
        if self._finding:
            return self.pick()
        return AudioRefused(reason="no such file")


class ScriptedAdapter:
    def __init__(self, source: AudioSource | None, schema: Schema = SCHEMA) -> None:
        self._source: AudioSource | None = source
        self._schema: Schema = schema

    @property
    def schema(self) -> Schema:
        return self._schema

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return [Problem(category=Category.FATAL, message="no file", detail="path")]

    def location(self, _section: Section, /) -> str:
        return "scripted"

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[AudioSource | None]:
        yield self._source


class SilentScriptedAdapter(ScriptedAdapter):
    @override
    def problems(self, _section: Section, /) -> list[Problem]:
        return []


class TestAnAudioSourceConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> SilentScriptedAdapter:
        return SilentScriptedAdapter(Scripted(b"\x01\x00", AudioUnreadable(reason="cut")))

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return {}


class TestAnAudioSourceGivingNoAudioConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> SilentScriptedAdapter:
        return SilentScriptedAdapter(None)

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return {}


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_setting_without_a_description_is_wrong() -> None:
    assert undescribed(ScriptedAdapter(None, UNDESCRIBED)) == ["the setting loop has no description"]


def test_an_adapter_without_properties_has_no_setting_to_describe() -> None:
    assert undescribed(ScriptedAdapter(None, {})) == []


def test_the_problems_of_a_section_are_told_with_their_category_and_detail() -> None:
    assert problems(ScriptedAdapter(None), {}) == ["fatal: no file (path)"]


def test_a_location_named_by_an_empty_string_is_wrong() -> None:
    assert (unplaced("/music"), unplaced("")) == ([], ["the location is an empty string"])


def test_a_frame_that_is_not_whole_samples_is_wrong() -> None:
    assert picked(Scripted(b"\x01\x00", b"\x01")) == ["1 bytes are not whole samples"]


def test_a_refusal_to_pick_is_not_wrong() -> None:
    assert picked(Scripted(refusing=True)) == []


def test_an_unreadable_frame_is_not_wrong() -> None:
    assert picked(Scripted(AudioUnreadable(reason="cut"))) == []


def test_at_most_a_few_frames_are_read() -> None:
    assert picked(Scripted(b"\x01\x00", b"\x01\x00", b"\x01\x00", b"\x01")) == []


def test_a_relative_path_that_is_found_is_wrong() -> None:
    assert found(Scripted(finding=True)) == ["no/such/file.wav, a relative path to nothing, was found"]


def test_a_relative_path_that_is_refused_is_not_wrong() -> None:
    assert found(Scripted()) == []
