from typing import Final

import pytest
from aican_effect.discovery import effect_adapter
from aican_effect_ffmpeg.adapter import FfmpegEffectAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.effect_conformance import EffectConformance

pytestmark = pytest.mark.anyio

CHAIN: Final[Section] = {
    "chain": [{"effect": "loudness"}, {"effect": "speed", "factor": 1.2}, {"effect": "compressor"}]
}


class TestTheFfmpegEffectsConform(EffectConformance, AdapterConformance):
    @pytest.fixture
    def effect_adapter(self) -> FfmpegEffectAdapter:
        return FfmpegEffectAdapter()

    @pytest.fixture
    def effect_section(self) -> Section:
        return CHAIN

    @pytest.fixture
    def adapter(self) -> FfmpegEffectAdapter:
        return FfmpegEffectAdapter()

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self) -> Section:
        return CHAIN


def test_the_adapter_is_found_by_the_name_ffmpeg_in_its_group() -> None:
    assert isinstance(effect_adapter("ffmpeg"), FfmpegEffectAdapter)


def test_the_adapter_can_always_run() -> None:
    assert FfmpegEffectAdapter().available()


def test_an_empty_table_raises_no_problem() -> None:
    assert FfmpegEffectAdapter().problems({}) == []


def test_an_effect_it_does_not_know_is_a_problem_naming_its_place() -> None:
    assert [each.detail for each in FfmpegEffectAdapter().problems({"chain": [{"effect": "echo"}]})] == ["chain.0"]


async def test_the_chain_opened_follows_its_table() -> None:
    async with FfmpegEffectAdapter().opened(CHAIN, context("effects", CHAIN)) as effects:
        assert effects.fingerprint.startswith("ebur128=target=-23.0,atempo=1.2,acompressor=")
