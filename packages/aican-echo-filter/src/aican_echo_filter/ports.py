from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


class EchoFilter(Protocol):
    def said(self, sentence: str, at: float, /) -> None: ...
    def echoes(self, words: str, /) -> bool: ...


@runtime_checkable
class EchoFilterAdapter(Adapter[EchoFilter], Protocol):
    pass
