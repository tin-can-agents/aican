from dataclasses import dataclass, field, replace
from functools import partial, reduce
from typing import TYPE_CHECKING, Final, Protocol, override

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
import pooch
import soxr
from aican_audio.pcm import Samples, to_float
from aican_voice_detector.ports import VoiceDetector

from aican_voice_detector_silero.domain.windows import WINDOW, whole

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

SILERO_RATE: Final = 16000
CONTEXT: Final = 64
STATE_SHAPE: Final = (2, 1, 128)
_RATE_INPUT: Final = np.array(SILERO_RATE, dtype=np.int64)


class Session(Protocol):
    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.float32] | npt.NDArray[np.int64]]
    ) -> Sequence[npt.NDArray[np.float32]]: ...


class Retrieve(Protocol):
    def __call__(self, url: str, /, *, known_hash: str, progressbar: bool) -> str: ...


class StartSession(Protocol):
    def __call__(self, path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> Session: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Runtime:
    retrieve: Retrieve
    session: StartSession


def load_silero(runtime: Runtime, url: str, known_hash: str) -> Session:
    options = ort.SessionOptions()
    options.inter_op_num_threads = 1
    options.intra_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.log_severity_level = 4
    path = runtime.retrieve(url, known_hash=known_hash, progressbar=False)
    return runtime.session(path, sess_options=options, providers=["CPUExecutionProvider"])


def _zeros(*shape: int) -> npt.NDArray[np.float32]:
    return np.zeros(shape, dtype=np.float32)


@dataclass(frozen=True, slots=True, kw_only=True)
class Silero:
    pending: Samples = field(default_factory=lambda: _zeros(0))
    context: npt.NDArray[np.float32] = field(default_factory=lambda: _zeros(1, CONTEXT))
    state: npt.NDArray[np.float32] = field(default_factory=lambda: _zeros(*STATE_SHAPE))
    probability: float = 0.0


def _score(session: Session, state: Silero, window: Samples) -> Silero:
    framed = np.concatenate([state.context, window.reshape(1, WINDOW)], axis=1)
    output, after = session.run(None, {"input": framed, "state": state.state, "sr": _RATE_INPUT})
    return replace(state, context=framed[:, -CONTEXT:], state=after, probability=float(np.max(output)))


def listen(session: Session, state: Silero, pcm: bytes, rate: int) -> Silero:
    samples = np.concatenate([state.pending, soxr.resample(to_float(pcm), rate, SILERO_RATE)])
    usable = whole(samples.size)
    scored = reduce(
        lambda current, window: _score(session, current, window), samples[:usable].reshape(-1, WINDOW), state
    )
    return replace(scored, pending=samples[usable:])


@dataclass(slots=True, kw_only=True)
class SileroDetector(VoiceDetector):
    session: Session
    voice_probability: float
    state: Silero = field(default_factory=Silero)

    @property
    @override
    def threshold(self) -> float:
        return self.voice_probability

    @override
    def probability(self, pcm: bytes, rate: int, /) -> float:
        self.state = listen(self.session, self.state, pcm, rate)
        return self.state.probability


def opened_detector(runtime: Runtime, url: str, known_hash: str, voice_probability: float) -> SileroDetector:
    return SileroDetector(session=load_silero(runtime, url, known_hash), voice_probability=voice_probability)


start: Final = partial(opened_detector, Runtime(retrieve=pooch.retrieve, session=ort.InferenceSession))
