from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Section


class ToolSound(Protocol):
    def heard(self) -> AsyncGenerator[bytes]: ...


@runtime_checkable
class ToolSoundAdapter(Adapter[ToolSound], Protocol):
    def output(self, section: Section, /) -> str | None: ...
