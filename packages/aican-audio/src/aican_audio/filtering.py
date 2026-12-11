from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

import av
import numpy as np
import numpy.typing as npt
from av.error import BlockingIOError as NothingYet
from av.error import EOFError as Ended
from av.filter import Graph

if TYPE_CHECKING:
    from collections.abc import Iterator

type Filter = tuple[str, str]
type SampleFormat = Literal["s16", "flt"]

FRAMES_PER_SECOND: Final = 50
PCM: Final[SampleFormat] = "s16"


def _pulled(graph: Graph) -> Iterator[bytes]:
    while True:
        try:
            frame = graph.pull()
        except NothingYet, Ended:
            return
        yield frame.to_ndarray().tobytes()


def _samples(pcm: bytes, sample_format: SampleFormat) -> npt.NDArray[np.int16] | npt.NDArray[np.float32]:
    if sample_format == PCM:
        return np.frombuffer(pcm, dtype=np.int16)
    return np.frombuffer(pcm, dtype=np.float32)


@dataclass(frozen=True, slots=True, kw_only=True)
class Filtering:
    graph: Graph
    rate: int
    sample_format: SampleFormat

    def push(self, pcm: bytes, /) -> bytes:
        samples = _samples(pcm, self.sample_format)
        step = self.rate // FRAMES_PER_SECOND
        for start in range(0, samples.size, step):
            frame = av.AudioFrame.from_ndarray(
                samples[start : start + step].reshape(1, -1), format=self.sample_format, layout="mono"
            )
            frame.sample_rate = self.rate
            self.graph.push(frame)
        return b"".join(_pulled(self.graph))

    def end(self) -> bytes:
        self.graph.push(None)
        return b"".join(_pulled(self.graph))


def filtering(filters: tuple[Filter, ...], *, rate: int, sample_format: SampleFormat) -> Filtering:
    graph = Graph()
    _ = graph.link_nodes(
        graph.add_abuffer(format=sample_format, sample_rate=rate, layout="mono"),
        *(graph.add(name, arguments) for name, arguments in filters),
        graph.add("aformat", f"sample_fmts={PCM}"),
        graph.add("abuffersink"),
    )
    graph.configure()
    return Filtering(graph=graph, rate=rate, sample_format=sample_format)
