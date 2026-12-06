from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from aican_audio.pcm import SAMPLE_BYTES
from aican_input_processor.audio import RATE
from livekit import rtc

from aican_input_processor_livekit.delay import PyroomacousticsDelay

if TYPE_CHECKING:
    from aican_input_processor.ports import DelayEstimator

BLOCK: Final = 0.01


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
        return round(self.rate * BLOCK)

    def _frame(self, pcm: bytes) -> rtc.AudioFrame:
        return rtc.AudioFrame(pcm.ljust(self._samples * SAMPLE_BYTES, b"\x00"), self.rate, 1, self._samples)

    def _block(self, heard: bytes, reference: bytes) -> bytes:
        self.module.process_reverse_stream(self._frame(reference))
        self.module.set_stream_delay_ms(round(self.stream_delay * 1000))
        frame = self._frame(heard)
        self.module.process_stream(frame)
        return frame.data.tobytes()[: len(heard)]

    def __call__(self, heard: bytes, reference: bytes, /) -> bytes:
        size = self._samples * SAMPLE_BYTES
        return b"".join(
            self._block(heard[start : start + size], reference[start : start + size])
            for start in range(0, len(heard), size)
        )


def opened_processor(stream_delay: float, *, estimating: bool) -> LiveKitEchoCancellation:
    estimator = PyroomacousticsDelay(rate=RATE) if estimating else None
    return LiveKitEchoCancellation(rate=RATE, stream_delay=stream_delay, estimator=estimator)
