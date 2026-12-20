from pathlib import Path
from typing import cast

import pytest
from aican_kernel.adapter import Section
from aican_recording.ports import Stream
from aican_recording_files.adapter import FilesRecordingAdapter
from aican_recording_files.implementation.disk.wav_files import WavFiles
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.recording_conformance import RecordingConformance

pytestmark = pytest.mark.anyio


class TestFilesRecordingConforms(RecordingConformance, AdapterConformance):
    @pytest.fixture
    def recording_adapter(self) -> FilesRecordingAdapter:
        return FilesRecordingAdapter()

    @pytest.fixture
    def recording_section(self, tmp_path: Path) -> Section:
        return {"directory": str(tmp_path)}

    @pytest.fixture
    def adapter(self, recording_adapter: FilesRecordingAdapter) -> FilesRecordingAdapter:
        return recording_adapter

    @pytest.fixture
    def section(self, recording_section: Section) -> Section:
        return recording_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def opened(section: Section) -> WavFiles:
    async with FilesRecordingAdapter().opened(section, context("recording", section)) as takes:
        return cast("WavFiles", takes)


async def test_the_files_are_written_under_the_directory_of_the_settings(tmp_path: Path) -> None:
    assert (await opened({"directory": str(tmp_path)})).directory == tmp_path


async def test_the_directory_may_start_from_the_home_directory() -> None:
    assert (await opened({"directory": "~/recordings"})).directory == Path.home() / "recordings"


async def test_the_files_keep_seven_days_and_a_little_jitter_by_default() -> None:
    takes = await opened({})
    assert (takes.kept, takes.jitter) == (7, 0.06)


async def test_the_days_and_the_jitter_the_bridge_hands_are_those_of_the_files() -> None:
    takes = await opened({"retention": 3, "jitter": 0.02})
    assert (takes.kept, takes.jitter) == (3, 0.02)


async def test_the_files_kept_forever_have_no_day_deleted() -> None:
    assert (await opened({"retention": "forever"})).kept is None


async def test_both_streams_are_kept_by_default() -> None:
    assert (await opened({})).streams == frozenset(Stream)


async def test_a_stream_the_settings_leave_out_is_not_asked_for() -> None:
    assert (await opened({"heard": False})).streams == frozenset({Stream.PLAYED})
    assert (await opened({"played": "false"})).streams == frozenset({Stream.HEARD})


def test_a_shared_key_in_the_table_of_the_adapter_is_a_problem() -> None:
    assert [problem.detail for problem in FilesRecordingAdapter().problems({"retention": 1})] == ["retention"]


def test_it_is_available_everywhere() -> None:
    assert FilesRecordingAdapter().available()
