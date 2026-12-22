from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.events import Event
    from aican_kernel.problems import Problem

type Section = Mapping[str, object]
type Schema = Mapping[str, object]


class Publish(Protocol):
    async def __call__(self, event: Event, /) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    brick: str
    clock: Callable[[], float]
    publish: Publish
    section: Callable[[], Section]


@runtime_checkable
class Adapter[P](Protocol):
    @property
    def schema(self) -> Schema: ...
    def available(self) -> bool: ...
    def problems(self, section: Section, /) -> list[Problem]: ...
    def opened(self, section: Section, context: Context, /) -> AbstractAsyncContextManager[P]: ...
