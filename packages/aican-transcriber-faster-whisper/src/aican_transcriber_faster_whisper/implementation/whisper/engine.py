from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol

import anyio
import faster_whisper
from aican_audio.pcm import resample, to_float

from aican_transcriber_faster_whisper.domain.transcription import transcript

if TYPE_CHECKING:
    from collections.abc import Iterable

    import numpy as np
    import numpy.typing as npt
    from aican_transcriber.transcript import Transcript

    from aican_transcriber_faster_whisper.domain.transcription import Segment

WHISPER_RATE: Final = 16000


class WhisperModel(Protocol):
    def transcribe(
        self,
        audio: npt.NDArray[np.float32],
        *,
        language: str | None = None,
        beam_size: int = 5,
        vad_filter: bool = False,
        condition_on_previous_text: bool = True,
    ) -> tuple[Iterable[Segment], object]: ...


class StartModel(Protocol):
    def __call__(
        self, model_size_or_path: str, /, *, revision: str | None, device: str, compute_type: str
    ) -> WhisperModel: ...


def _transcribe(model: WhisperModel, pcm: bytes, rate: int, language: str) -> Transcript:
    samples = to_float(resample(pcm, from_rate=rate, to_rate=WHISPER_RATE))
    segments, _ = model.transcribe(
        samples, language=language, beam_size=1, vad_filter=True, condition_on_previous_text=False
    )
    return transcript(tuple(segments))


@dataclass(frozen=True, slots=True)
class FasterWhisper:
    model: WhisperModel

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return await anyio.to_thread.run_sync(partial(_transcribe, self.model, pcm, rate, language))


async def load_whisper(
    whisper_model: StartModel, model: str, *, revision: str | None, device: str, compute_type: str
) -> FasterWhisper:
    loaded = await anyio.to_thread.run_sync(
        partial(whisper_model, model, revision=revision, device=device, compute_type=compute_type)
    )
    return FasterWhisper(loaded)


start: Final = partial(load_whisper, faster_whisper.WhisperModel)
