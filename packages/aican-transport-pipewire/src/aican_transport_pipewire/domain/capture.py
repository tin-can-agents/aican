from dataclasses import dataclass
from typing import Final

from aican_transport.audio import BLOCK, WIDTH
from aican_transport.received import Frame, Speaker

MICROPHONE: Final = Speaker(id="microphone", name="Microphone")


@dataclass(frozen=True, slots=True, kw_only=True)
class Capture:
    pcm: bytes
    position: int

    @property
    def held(self) -> int:
        return len(self.pcm) // WIDTH


NOTHING_CAPTURED: Final = Capture(pcm=b"", position=0)


def _followed(capture: Capture, position: int) -> Capture:
    return capture if position == capture.position + capture.held else Capture(pcm=b"", position=position)


def framed(capture: Capture, pcm: bytes, *, position: int, at: float, rate: int) -> tuple[Capture, Frame | None]:
    before = _followed(capture, position)
    after = Capture(pcm=before.pcm + pcm, position=before.position)
    whole = after.held // BLOCK * BLOCK
    if not whole:
        return after, None
    frame = Frame(
        pcm=after.pcm[: whole * WIDTH], at=at - before.held / rate, position=after.position, speaker=MICROPHONE
    )
    return Capture(pcm=after.pcm[whole * WIDTH :], position=after.position + whole), frame
