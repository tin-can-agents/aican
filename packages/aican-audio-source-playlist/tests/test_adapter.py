from pathlib import Path

import pytest
from aican_audio_source_playlist.adapter import PlaylistAudioSourceAdapter
from aican_audio_source_playlist.implementation.disk.playlists import Playlists
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio


class TestPlaylistAudioSourceConforms(AudioSourceConformance, AdapterConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> PlaylistAudioSourceAdapter:
        return PlaylistAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self, tmp_path: Path) -> Section:
        _ = (tmp_path / "hold.m3u").write_text("hold.wav", encoding="utf-8")
        return {"path": str(tmp_path)}

    @pytest.fixture
    def adapter(self, audio_source_adapter: PlaylistAudioSourceAdapter) -> PlaylistAudioSourceAdapter:
        return audio_source_adapter

    @pytest.fixture
    def section(self, audio_source_section: Section) -> Section:
        return audio_source_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_reads_the_playlist_it_is_given(tmp_path: Path) -> None:
    section = {"path": str(tmp_path)}
    async with PlaylistAudioSourceAdapter().opened(section, context("audio_source", section)) as source:
        assert source == Playlists(path=tmp_path, timeout=10.0)


def test_it_says_where_the_playlist_is() -> None:
    assert PlaylistAudioSourceAdapter().location({"path": "~/jazz.m3u"}) == str(Path.home() / "jazz.m3u")


def test_a_missing_path_is_not_a_problem() -> None:
    assert PlaylistAudioSourceAdapter().problems({}) == []


def test_a_setting_it_does_not_know_is_a_problem() -> None:
    assert [problem.detail for problem in PlaylistAudioSourceAdapter().problems({"colour": "red"})] == ["colour"]


def test_it_is_available_everywhere() -> None:
    assert PlaylistAudioSourceAdapter().available()
