import pytest
from aican_input_processor_livekit.adapter import LiveKitInputProcessorAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import context
from aican_testing.input_processor_conformance import InputProcessorConformance

pytestmark = pytest.mark.anyio

TOLD: Section = {"stream_delay": 0.23}
FIXED: Section = {"delay_estimator": "none"}


class TestLiveKitConforms(InputProcessorConformance):
    @pytest.fixture
    def input_processor_adapter(self) -> LiveKitInputProcessorAdapter:
        return LiveKitInputProcessorAdapter()

    @pytest.fixture
    def input_processor_section(self) -> Section:
        return TOLD


async def test_webrtc_is_told_the_stream_delay_of_its_settings_and_leaves_it_to_the_stage() -> None:
    async with LiveKitInputProcessorAdapter().opened(TOLD, context("input_processing")) as processor:
        assert processor is not None
        assert processor.lead == 0.23


async def test_the_delay_of_the_echo_is_estimated_by_default() -> None:
    async with LiveKitInputProcessorAdapter().opened(TOLD, context("input_processing")) as processor:
        assert processor is not None
        assert processor.estimator is not None


async def test_nothing_estimates_the_delay_when_the_settings_keep_it_fixed() -> None:
    async with LiveKitInputProcessorAdapter().opened(FIXED, context("input_processing")) as processor:
        assert processor is not None
        assert processor.estimator is None


def test_it_is_available_everywhere() -> None:
    assert LiveKitInputProcessorAdapter().available()


def test_a_stream_delay_webrtc_does_not_accept_is_a_problem() -> None:
    problems = LiveKitInputProcessorAdapter().problems({"stream_delay": 0.501})
    assert [problem.detail for problem in problems] == ["stream_delay"]
