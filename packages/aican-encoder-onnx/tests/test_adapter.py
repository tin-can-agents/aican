import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import pytest
from aican_encoder.discovery import encoder_adapter
from aican_encoder_onnx.adapter import LAUNCH, OnnxEncoderAdapter
from aican_encoder_onnx.implementation.onnx.engine import Runtime, loaded
from aican_kernel.adapter import Section
from aican_kernel.launches import Launch
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.encoder_conformance import EncoderConformance
from aican_testing.launch_conformance import LaunchConformance


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


VOCABULARY = 64
PADDING = 0


def downloaded(repo_id: str, filename: str, /, *, revision: str) -> str:
    return f"{repo_id}/{revision}/{filename}"


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeEncoding:
    ids: list[int]
    attention_mask: list[int]


def encoded(words: list[int], length: int) -> FakeEncoding:
    padding = [PADDING] * (length - len(words))
    return FakeEncoding(ids=words + padding, attention_mask=[1] * len(words) + padding)


def token(word: str) -> int:
    return 1 + sum(word.encode()) % (VOCABULARY - 1)


@dataclass(frozen=True, slots=True)
class FakeTokenizer:
    path: str

    def encode_batch(self, texts: list[str], /) -> Sequence[FakeEncoding]:
        tokens = [[token(word) for word in text.split()] for text in texts]
        return [encoded(words, max(map(len, tokens))) for words in tokens]

    def enable_truncation(self, max_length: int) -> None:
        assert max_length > 0

    def enable_padding(self) -> None:
        assert self.path


@dataclass(frozen=True, slots=True)
class FakeSession:
    path: str

    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.int64]]
    ) -> Sequence[npt.NDArray[np.float32]]:
        assert output_names is None
        return [np.eye(VOCABULARY, dtype=np.float32)[input_feed["input_ids"]]]


def started(path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> FakeSession:
    assert (sess_options.inter_op_num_threads, providers) == (1, ["CPUExecutionProvider"])
    return FakeSession(path)


RUNTIME = Runtime(hf_hub_download=downloaded, session=started, tokenizer=FakeTokenizer)


class TestConforms(EncoderConformance, AdapterConformance):
    @pytest.fixture
    def encoder_adapter(self) -> OnnxEncoderAdapter:
        return OnnxEncoderAdapter(engine=lambda: partial(loaded, RUNTIME))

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


@pytest.mark.integration
class TestTheRealEncoderConforms(TestConforms):
    @pytest.fixture
    def encoder_adapter(self) -> OnnxEncoderAdapter:
        return OnnxEncoderAdapter()


class TestTheOnnxEncoderLaunchConforms(LaunchConformance):
    @pytest.fixture
    def launch(self) -> Launch:
        return LAUNCH


def test_the_runtime_is_launched_with_its_telemetry_off() -> None:
    assert LAUNCH.variables({}) == {"ORT_DISABLE_TELEMETRY": "1"}


def test_the_tests_run_with_the_telemetry_of_the_runtime_off() -> None:
    assert LAUNCH.variables(os.environ) == {}


def test_the_adapter_is_found_by_the_name_onnx() -> None:
    assert isinstance(encoder_adapter("onnx"), OnnxEncoderAdapter)


def test_it_is_available_everywhere() -> None:
    assert OnnxEncoderAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in OnnxEncoderAdapter().problems({"colour": "red"})] == ["colour"]


@pytest.mark.anyio
async def test_the_model_and_the_tokenizer_are_downloaded_at_the_revision_of_the_section() -> None:
    section = {"model": "someone/a-model", "file": "a.onnx", "tokenizer": "a.json", "revision": "v1"}
    async with OnnxEncoderAdapter(engine=lambda: partial(loaded, RUNTIME)).opened(section, context("a")) as encoder:
        assert encoder == loaded(RUNTIME, "someone/a-model", "a.onnx", "a.json", "v1")


@pytest.mark.parametrize("texts", [["Stop."], ["Stop.", "Can you hear me?"]])
def test_the_encoder_gives_unit_vectors(texts: list[str]) -> None:
    vectors = loaded(RUNTIME, "a-model", "a.onnx", "a.json", "v1")(texts)
    assert np.allclose((vectors * vectors) @ np.ones_like(vectors[:1]).T, 1.0)


@pytest.mark.integration
@pytest.mark.anyio
async def test_the_real_encoder_puts_a_stop_closer_to_a_stop_than_to_thanks() -> None:
    async with OnnxEncoderAdapter().opened({}, context("understanding")) as encoder:
        scores = encoder.scorer([["Stop everything."], ["Thank you very much."]])("Stop, can you stop?")
    assert scores[0] > scores[1]


@pytest.mark.integration
@pytest.mark.anyio
async def test_the_real_encoder_gives_the_same_words_the_highest_score_there_is() -> None:
    async with OnnxEncoderAdapter().opened({}, context("understanding")) as encoder:
        assert encoder.scorer([["Stop."]])("Stop.") == pytest.approx([1.0])
