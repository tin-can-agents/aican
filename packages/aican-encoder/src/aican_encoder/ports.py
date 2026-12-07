from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

type Scores = Callable[[str], Sequence[float]]


@runtime_checkable
class Encoder(Protocol):
    def scorer(self, examples: Sequence[Sequence[str]], /) -> Scores: ...


@runtime_checkable
class EncoderAdapter(Adapter[Encoder], Protocol):
    pass
