import pytest
from aican_kernel.adapter import Section
from aican_recording_none.adapter import NoRecordingAdapter
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.recording_conformance import RecordingConformance

pytestmark = pytest.mark.anyio


class TestNoRecordingConforms(RecordingConformance, AdapterConformance):
    @pytest.fixture
    def recording_adapter(self) -> NoRecordingAdapter:
        return NoRecordingAdapter()

    @pytest.fixture
    def recording_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, recording_adapter: NoRecordingAdapter) -> NoRecordingAdapter:
        return recording_adapter

    @pytest.fixture
    def section(self, recording_section: Section) -> Section:
        return recording_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_gives_nowhere_to_keep_a_take() -> None:
    async with NoRecordingAdapter().opened({}, context("recording", {})) as takes:
        assert takes is None


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoRecordingAdapter().problems({"directory": "x"})] == ["directory"]


def test_it_is_available_everywhere() -> None:
    assert NoRecordingAdapter().available()
