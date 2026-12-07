import pytest
from aican_encoder.discovery import encoder_adapter
from aican_encoder_onnx.adapter import OnnxEncoderAdapter
from aican_kernel.adapter import Section
from aican_testing.encoder_conformance import EncoderConformance


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class TestConforms(EncoderConformance):
    @pytest.fixture
    def encoder_adapter(self) -> OnnxEncoderAdapter:
        return OnnxEncoderAdapter()

    @pytest.fixture
    def encoder_section(self) -> Section:
        return {}


def test_the_adapter_is_found_by_the_name_onnx() -> None:
    assert isinstance(encoder_adapter("onnx"), OnnxEncoderAdapter)


def test_it_is_available_everywhere() -> None:
    assert OnnxEncoderAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in OnnxEncoderAdapter().problems({"colour": "red"})] == ["colour"]
