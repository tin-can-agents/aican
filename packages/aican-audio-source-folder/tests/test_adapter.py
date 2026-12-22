from pathlib import Path

import pytest
from aican_audio_source_folder.adapter import FolderAudioSourceAdapter
from aican_audio_source_folder.implementation.disk.folder import AudioFolder
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio


class TestFolderAudioSourceConforms(AudioSourceConformance, AdapterConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> FolderAudioSourceAdapter:
        return FolderAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self, tmp_path: Path) -> Section:
        _ = (tmp_path / "hold.wav").write_bytes(b"")
        return {"directories": [str(tmp_path)]}

    @pytest.fixture
    def adapter(self, audio_source_adapter: FolderAudioSourceAdapter) -> FolderAudioSourceAdapter:
        return audio_source_adapter

    @pytest.fixture
    def section(self, audio_source_section: Section) -> Section:
        return audio_source_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_reads_the_folders_it_is_given(tmp_path: Path) -> None:
    section = {"directories": [str(tmp_path)]}
    async with FolderAudioSourceAdapter().opened(section, context("audio_source", section)) as source:
        assert source == AudioFolder(directories=(tmp_path,), subfolders=True)


async def test_it_leaves_the_subfolders_out_when_asked(tmp_path: Path) -> None:
    section: Section = {"directories": [str(tmp_path)], "subfolders": False}
    async with FolderAudioSourceAdapter().opened(section, context("audio_source", section)) as source:
        assert source == AudioFolder(directories=(tmp_path,), subfolders=False)


def test_it_says_the_folders_it_reads_from() -> None:
    assert FolderAudioSourceAdapter().location({"directories": ["/music", "/clips"]}) == "/music, /clips"


def test_a_leading_tilde_stands_for_the_home_directory() -> None:
    assert FolderAudioSourceAdapter().location({"directories": ["~/clips"]}) == str(Path.home() / "clips")


def test_no_folder_is_a_problem() -> None:
    assert [problem.detail for problem in FolderAudioSourceAdapter().problems({"directories": []})] == ["directories"]


def test_a_missing_setting_is_a_problem() -> None:
    assert [problem.detail for problem in FolderAudioSourceAdapter().problems({})] == ["directories"]


def test_it_is_available_everywhere() -> None:
    assert FolderAudioSourceAdapter().available()
