from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from aican_kernel.adapter import Adapter


@dataclass(frozen=True, slots=True, kw_only=True)
class Method:
    destination: str
    path: str
    interface: str
    member: str
    signature: str
    returns: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Property:
    destination: str
    path: str
    interface: str
    name: str
    signature: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    value: object


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    reason: str


type Outcome = Done | Failed


@runtime_checkable
class ToolCalls(Protocol):
    async def call(self, method: Method, values: tuple[object, ...], /) -> Outcome: ...
    async def read(self, read: Property, /) -> Outcome: ...
    async def write(self, written: Property, value: object, /) -> Outcome: ...


@runtime_checkable
class ToolCallAdapter(Adapter[ToolCalls], Protocol):
    pass
