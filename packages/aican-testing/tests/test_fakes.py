import pytest
from aican_encoder.ports import EncoderAdapter
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.encoder_conformance import EncoderConformance
from aican_testing.fakes import fake_encoder, fake_transcriber, fake_turn_detector, fake_voice_detector
from aican_testing.transcriber_conformance import TranscriberConformance
from aican_testing.turn_detector_conformance import TurnDetectorConformance
from aican_testing.voice_detector_conformance import VoiceDetectorConformance
from aican_transcriber.ports import TranscriberAdapter
from aican_turn_detector.ports import TurnDetectorAdapter
from aican_voice_detector.ports import VoiceDetectorAdapter

pytestmark = pytest.mark.anyio


@pytest.fixture
def section() -> Section:
    return {}


@pytest.fixture
def settled() -> Settled:
    return said_nothing


class TestTheFakeEncoderConforms(EncoderConformance, AdapterConformance):
    @pytest.fixture
    def encoder_adapter(self) -> EncoderAdapter:
        return fake_encoder()

    @pytest.fixture
    def encoder_section(self) -> Section:
        return {"score": 0.9}

    @pytest.fixture
    def adapter(self, encoder_adapter: EncoderAdapter) -> EncoderAdapter:
        return encoder_adapter


class TestTheFakeVoiceDetectorConforms(VoiceDetectorConformance, AdapterConformance):
    @pytest.fixture
    def voice_detector_adapter(self) -> VoiceDetectorAdapter:
        return fake_voice_detector()

    @pytest.fixture
    def voice_detector_section(self) -> Section:
        return {"threshold": 0.6}

    @pytest.fixture
    def adapter(self, voice_detector_adapter: VoiceDetectorAdapter) -> VoiceDetectorAdapter:
        return voice_detector_adapter


class TestTheFakeTurnDetectorConforms(TurnDetectorConformance, AdapterConformance):
    @pytest.fixture
    def turn_detector_adapter(self) -> TurnDetectorAdapter:
        return fake_turn_detector()

    @pytest.fixture
    def turn_detector_section(self) -> Section:
        return {"threshold": 0.6}

    @pytest.fixture
    def adapter(self, turn_detector_adapter: TurnDetectorAdapter) -> TurnDetectorAdapter:
        return turn_detector_adapter


class TestTheFakeTranscriberConforms(TranscriberConformance, AdapterConformance):
    @pytest.fixture
    def transcriber_adapter(self) -> TranscriberAdapter:
        return fake_transcriber()

    @pytest.fixture
    def transcriber_section(self) -> Section:
        return {"text": "Hi."}

    @pytest.fixture
    def adapter(self, transcriber_adapter: TranscriberAdapter) -> TranscriberAdapter:
        return transcriber_adapter


def test_a_fake_is_available_everywhere() -> None:
    assert fake_encoder().available()


def test_a_problem_of_a_section_is_told_with_its_key() -> None:
    problems = fake_voice_detector().problems({"threshold": "high"})
    assert [(problem.detail, problem.category) for problem in problems] == [("threshold", Category.COULD_NOT_START)]


async def test_the_fake_turn_detector_tells_its_threshold() -> None:
    async with fake_turn_detector().opened({"threshold": 0.7}, context("end_of_turn", {"threshold": 0.7})) as detector:
        assert detector.attributes == {"aican.hearing.turn_threshold": 0.7}


async def test_the_fake_transcriber_hears_what_its_section_says() -> None:
    async with fake_transcriber().opened(
        {"text": "Hi."}, context("speech_recognition", {"text": "Hi."})
    ) as transcriber:
        assert transcriber.attributes == {"aican.fake.text": "Hi."}
