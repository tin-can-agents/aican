import math
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Final, Protocol

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import soxr
from aican_audio.pcm import Samples, to_float
from huggingface_hub import hf_hub_download
from transformers import WhisperFeatureExtractor

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from aican_turn_detector_smart_turn.settings import SmartTurnSettings

SMART_TURN_RATE: Final = 16000
SECONDS: Final = 8
MEL_BINS: Final = 80
FRAMES: Final = 800
NORMALIZATION_FLOOR: Final = 1e-7


@cache
def _extractor() -> WhisperFeatureExtractor:
    return WhisperFeatureExtractor(feature_size=MEL_BINS, sampling_rate=SMART_TURN_RATE, chunk_length=SECONDS)


class Session(Protocol):
    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32]]
    ) -> Sequence[npt.NDArray[np.float32]]: ...


def load_session(repository: str, file: str, revision: str) -> Session:
    options = ort.SessionOptions()
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    path = hf_hub_download(repository, file, revision=revision)
    return ort.InferenceSession(path, sess_options=options, providers=["CPUExecutionProvider"])


def _last_seconds(samples: Samples) -> Samples:
    size = SECONDS * SMART_TURN_RATE
    return np.pad(samples[-size:], (max(0, size - samples.size), 0))


def _normalized(samples: Samples) -> Samples:
    spread = math.sqrt(float(np.var(samples)) + NORMALIZATION_FLOOR)
    return ((samples - float(np.mean(samples))) / spread).astype(np.float32)


def features(pcm: bytes, rate: int) -> npt.NDArray[np.float32]:
    samples = _normalized(_last_seconds(soxr.resample(to_float(pcm), rate, SMART_TURN_RATE)))
    extracted = _extractor()(samples, sampling_rate=SMART_TURN_RATE, return_tensors="np")
    return extracted["input_features"][:, :, :FRAMES].astype(np.float32)


def completion(session: Session, pcm: bytes, rate: int) -> float:
    return float(np.max(session.run(None, {"input_features": features(pcm, rate)})[0]))


@dataclass(frozen=True, slots=True, kw_only=True)
class SmartTurnDetector:
    session: Session
    short_pause: float
    unfinished_silence: float
    threshold: float

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.hearing.smart_turn": True, "aican.hearing.turn_threshold": self.threshold}

    def probability(self, pcm: bytes, rate: int, /) -> float:
        return completion(self.session, pcm, rate)


def opened_detector(settings: SmartTurnSettings) -> SmartTurnDetector:
    return SmartTurnDetector(
        session=load_session(settings.model, settings.file, settings.revision),
        short_pause=settings.short_pause,
        unfinished_silence=settings.unfinished_silence,
        threshold=settings.turn_threshold,
    )
