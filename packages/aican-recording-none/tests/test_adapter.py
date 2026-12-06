import pytest
from aican_kernel.adapter import Section
from aican_recording_none.adapter import NoRecordingAdapter
from aican_testing.conformance import context
from aican_testing.recording_conformance import RecordingConformance

pytestmark = pytest.mark.anyio


class TestNoRecordingConforms(RecordingConformance):
    @pytest.fixture
    def recording_adapter(self) -> NoRecordingAdapter:
        return NoRecordingAdapter()

    @pytest.fixture
    def recording_section(self) -> Section:
        return {}


async def test_it_gives_nowhere_to_keep_a_take() -> None:
    async with NoRecordingAdapter().opened({}, context("recording")) as takes:
        assert takes is None


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoRecordingAdapter().problems({"directory": "x"})] == ["directory"]


def test_it_is_available_everywhere() -> None:
    assert NoRecordingAdapter().available()
