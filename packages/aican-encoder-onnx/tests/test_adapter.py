import numpy as np
import pytest
from aican_encoder.discovery import encoder_adapter
from aican_encoder_onnx.adapter import LAUNCH, OnnxEncoderAdapter
from aican_encoder_onnx.implementation.onnx.engine import OnnxEncoder, loaded
from aican_encoder_onnx.settings import OnnxSettings
from aican_kernel.adapter import Section
from aican_kernel.launches import Launch
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.encoder_conformance import EncoderConformance
from aican_testing.launch_conformance import LaunchConformance


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class TestConforms(EncoderConformance, AdapterConformance):
    @pytest.fixture
    def encoder_adapter(self) -> OnnxEncoderAdapter:
        return OnnxEncoderAdapter()

    @pytest.fixture
    def encoder_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, encoder_adapter: OnnxEncoderAdapter) -> OnnxEncoderAdapter:
        return encoder_adapter

    @pytest.fixture
    def section(self, encoder_section: Section) -> Section:
        return encoder_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


class TestTheOnnxEncoderLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({}) == {"ORT_DISABLE_TELEMETRY": "1"}


def test_the_adapter_is_found_by_the_name_onnx() -> None:
    assert isinstance(encoder_adapter("onnx"), OnnxEncoderAdapter)


def test_it_is_available_everywhere() -> None:
    assert OnnxEncoderAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in OnnxEncoderAdapter().problems({"colour": "red"})] == ["colour"]


def default_encoder() -> OnnxEncoder:
    settings = OnnxSettings()
    return loaded(settings.model, settings.file, settings.tokenizer, settings.revision)


def test_the_encoder_gives_unit_vectors() -> None:
    vectors = default_encoder()(["Stop.", "Can you hear me?"])
    assert np.allclose((vectors * vectors) @ np.ones_like(vectors[:1]).T, 1.0)


def test_the_encoder_puts_a_stop_closer_to_a_stop_than_to_thanks() -> None:
    scores = default_encoder().scorer([["Stop everything."], ["Thank you very much."]])("Stop, can you stop?")
    assert scores[0] > scores[1]
