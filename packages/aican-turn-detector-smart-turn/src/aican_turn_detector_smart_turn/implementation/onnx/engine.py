import math
from dataclasses import dataclass
from functools import cache, partial
from typing import TYPE_CHECKING, Final, Protocol, override

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import soxr
from aican_audio.pcm import Samples, to_float
from aican_turn_detector.ports import TurnDetector
from huggingface_hub import hf_hub_download
from transformers import WhisperFeatureExtractor

from aican_turn_detector_smart_turn.domain.window import RATE, SECONDS, SIZE, missing

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from aican_turn_detector_smart_turn.domain.judgement import Judgement

MEL_BINS: Final = 80
FRAMES: Final = 800
NORMALIZATION_FLOOR: Final = 1e-7


@cache
def _extractor() -> WhisperFeatureExtractor:
    return WhisperFeatureExtractor(feature_size=MEL_BINS, sampling_rate=RATE, chunk_length=SECONDS)


class Session(Protocol):
    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32]]
    ) -> Sequence[npt.NDArray[np.float32]]: ...


class Download(Protocol):
    def __call__(self, repo_id: str, filename: str, /, *, revision: str) -> str: ...


class StartSession(Protocol):
    def __call__(self, path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> Session: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Runtime:
    hf_hub_download: Download
    session: StartSession


def load_session(runtime: Runtime, repository: str, file: str, revision: str) -> Session:
    options = ort.SessionOptions()
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    path = runtime.hf_hub_download(repository, file, revision=revision)
    return runtime.session(path, sess_options=options, providers=["CPUExecutionProvider"])


def _last_seconds(samples: Samples) -> Samples:
    return np.pad(samples[-SIZE:], (missing(samples.size), 0))


def _normalized(samples: Samples) -> Samples:
    spread = math.sqrt(float(np.var(samples)) + NORMALIZATION_FLOOR)
    return ((samples - float(np.mean(samples))) / spread).astype(np.float32)


def features(pcm: bytes, rate: int) -> npt.NDArray[np.float32]:
    samples = _normalized(_last_seconds(soxr.resample(to_float(pcm), rate, RATE)))
    extracted = _extractor()(samples, sampling_rate=RATE, return_tensors="np")
    return extracted["input_features"][:, :, :FRAMES].astype(np.float32)


def completion(session: Session, pcm: bytes, rate: int) -> float:
    return float(np.max(session.run(None, {"input_features": features(pcm, rate)})[0]))


@dataclass(frozen=True, slots=True, kw_only=True)
class SmartTurnDetector(TurnDetector):
    session: Session
    judgement: Judgement

    @property
    @override
    def short_pause(self) -> float:
        return self.judgement.short_pause

    @property
    @override
    def unfinished_silence(self) -> float:
        return self.judgement.unfinished_silence

    @property
    @override
    def threshold(self) -> float:
        return self.judgement.threshold

    @property
    @override
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.hearing.smart_turn": True, "aican.hearing.turn_threshold": self.threshold}

    @override
    def probability(self, pcm: bytes, rate: int, /) -> float:
        return completion(self.session, pcm, rate)


def opened_detector(
    runtime: Runtime, repository: str, file: str, revision: str, judgement: Judgement
) -> SmartTurnDetector:
    return SmartTurnDetector(session=load_session(runtime, repository, file, revision), judgement=judgement)


start: Final = partial(opened_detector, Runtime(hf_hub_download=hf_hub_download, session=ort.InferenceSession))
