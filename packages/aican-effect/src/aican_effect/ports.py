from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


class Effect(Protocol):
    def push(self, pcm: bytes, /) -> bytes: ...
    def end(self) -> bytes: ...


@runtime_checkable
class Effects(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def started(self) -> Effect: ...
    def whole(self, pcm: bytes, /) -> bytes: ...


@runtime_checkable
class EffectAdapter(Adapter[Effects], Protocol):
    pass
