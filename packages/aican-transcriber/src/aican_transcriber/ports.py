from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_transcriber.transcript import Transcript


class Transcriber(Protocol):
    @property
    def attributes(self) -> Mapping[str, str]: ...
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript: ...


@runtime_checkable
class TranscriberAdapter(Adapter[Transcriber], Protocol):
    pass
