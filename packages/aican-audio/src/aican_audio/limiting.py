from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import av
import numpy as np
from av.error import BlockingIOError as NothingYet
from av.filter import Graph

from aican_audio.pcm import FULL_SCALE, SAMPLE_BYTES

if TYPE_CHECKING:
    from collections.abc import Iterator

OVERSAMPLING: Final = 4
LOOKAHEAD: Final = 5
RELEASE: Final = 50
FRAMES_PER_SECOND: Final = 50
PER_SECOND: Final = 1000


def _graph(ceiling: float, rate: int) -> Graph:
    limit = 10 ** (ceiling / 20)
    graph = Graph()
    _ = graph.link_nodes(
        graph.add_abuffer(format="flt", sample_rate=rate, layout="mono"),
        graph.add("aresample", str(rate * OVERSAMPLING)),
        graph.add("alimiter", f"limit={limit}:attack={LOOKAHEAD}:release={RELEASE}:level=disabled"),
        graph.add("aresample", str(rate)),
        graph.add("aformat", "sample_fmts=s16"),
        graph.add("abuffersink"),
    )
    graph.configure()
    return graph


def _pulled(graph: Graph) -> Iterator[bytes]:
    while True:
        try:
            frame = graph.pull()
        except NothingYet:
            return
        yield frame.to_ndarray().tobytes()


@dataclass(slots=True, kw_only=True)
class Limiter:
    graph: Graph
    rate: int
    delayed: int
    held: bytes = b""
    owed: int = 0

    def push(self, summed: bytes) -> bytes:
        samples = np.frombuffer(summed, dtype=np.float32) / np.float32(FULL_SCALE)
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="flt", layout="mono")
        frame.sample_rate = self.rate
        self.graph.push(frame)
        return b"".join(_pulled(self.graph))

    def __call__(self, summed: bytes, size: int, /) -> bytes:
        if not summed and self.owed <= 0:
            return b""
        self.owed = self.delayed if summed else self.owed - size
        ready = self.held + self.push(summed or np.zeros(size // SAMPLE_BYTES, dtype=np.float32).tobytes())
        self.held = ready[size:]
        return ready[:size]


def limiter(*, ceiling: float, rate: int) -> Limiter:
    warming = rate // FRAMES_PER_SECOND
    limiting = Limiter(graph=_graph(ceiling, rate), rate=rate, delayed=0)
    late = warming * SAMPLE_BYTES - len(limiting.push(np.zeros(warming, dtype=np.float32).tobytes()))
    limiting.delayed = rate * LOOKAHEAD // PER_SECOND * SAMPLE_BYTES + late
    return limiting
