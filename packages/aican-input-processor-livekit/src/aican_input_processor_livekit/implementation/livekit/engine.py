from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican_audio.pcm import SAMPLE_BYTES
from aican_input_processor.audio import RATE
from livekit import rtc

from aican_input_processor_livekit.domain.blocks import block_samples, blocks, filled, milliseconds

if TYPE_CHECKING:
    from aican_input_processor.ports import DelayEstimator


def _echo_canceller() -> rtc.AudioProcessingModule:
    return rtc.AudioProcessingModule(echo_cancellation=True)


@dataclass(slots=True, kw_only=True)
class LiveKitEchoCancellation:
    rate: int
    stream_delay: float
    estimator: DelayEstimator | None = None
    module: rtc.AudioProcessingModule = field(default_factory=_echo_canceller)

    @property
    def lead(self) -> float:
        return self.stream_delay

    @property
    def _samples(self) -> int:
        return block_samples(self.rate)

    @property
    def _size(self) -> int:
        return self._samples * SAMPLE_BYTES

    def _frame(self, pcm: bytes) -> rtc.AudioFrame:
        return rtc.AudioFrame(filled(pcm, self._size), self.rate, 1, self._samples)

    def _block(self, heard: bytes, reference: bytes) -> bytes:
        self.module.process_reverse_stream(self._frame(reference))
        self.module.set_stream_delay_ms(milliseconds(self.stream_delay))
        frame = self._frame(heard)
        self.module.process_stream(frame)
        return frame.data.tobytes()[: len(heard)]

    def __call__(self, heard: bytes, reference: bytes, /) -> bytes:
        return b"".join(self._block(block, played) for block, played in blocks(heard, reference, self._size))


def opened_processor(stream_delay: float, estimator: DelayEstimator | None) -> LiveKitEchoCancellation:
    return LiveKitEchoCancellation(rate=RATE, stream_delay=stream_delay, estimator=estimator)
