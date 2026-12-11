from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import override

import pytest
from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.ports import AudioSource
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Category, Problem
from aican_testing.audio_source_conformance import (
    AudioSourceConformance,
    found,
    given,
    nothing_wrong,
    problems,
    undescribed,
    unplaced,
)

pytestmark = pytest.mark.anyio

SCHEMA: Schema = {"properties": {"path": {"description": "The file."}}}
UNDESCRIBED: Schema = {"properties": {"path": {"description": "The file."}, "loop": {}}}


SONG = Track(
    title="Song", artist=None, address=Address(location="/song.mp3", shown="/song.mp3"), live=False, timeout=None
)
REFUSED = AudioRefused(reason="nothing to play")


class Scripted:
    def __init__(
        self,
        tracks: Tracks | AudioRefused = (SONG,),
        found: Tracks | AudioRefused | AudioAmbiguous = REFUSED,
    ) -> None:
        self._tracks: Tracks | AudioRefused = tracks
        self._found: Tracks | AudioRefused | AudioAmbiguous = found

    def tracks(self) -> Tracks | AudioRefused:
        return self._tracks

    def find(self, _asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        return self._found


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
        return SilentScriptedAdapter(Scripted())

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


def test_tracks_with_a_title_and_an_address_are_not_wrong() -> None:
    assert given(Scripted()) == []


def test_a_refusal_with_its_reason_is_not_wrong() -> None:
    assert given(Scripted(REFUSED)) == []


def test_a_refusal_without_a_reason_is_wrong() -> None:
    assert given(Scripted(AudioRefused(reason=""))) == ["a refusal gives no reason"]


def test_no_track_at_all_is_wrong() -> None:
    assert given(Scripted(())) == ["no track is given, rather than a refusal"]


def test_a_track_without_a_title_or_an_address_is_wrong() -> None:
    nowhere = replace(SONG, title="", address=Address(location="", shown=""))
    assert given(Scripted((nowhere,))) == ["a track has no title", " has no address"]


def test_what_names_nothing_and_is_refused_is_not_wrong() -> None:
    assert found(Scripted()) == []


def test_what_names_nothing_and_is_found_is_wrong() -> None:
    assert [wrong.endswith("was found") for wrong in found(Scripted(found=(SONG,)))] == [True]


def test_what_names_nothing_and_is_ambiguous_is_wrong() -> None:
    ambiguous = AudioAmbiguous(names=("one", "two"))
    assert [wrong.endswith("is ambiguous") for wrong in found(Scripted(found=ambiguous))] == [True]
