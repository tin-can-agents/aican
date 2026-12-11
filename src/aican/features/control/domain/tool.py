from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    alias: str
    command: str | None
    declared: Mapping[str, object]
    ways: tuple[str, ...]
    drawing: str | None
    server: Server | None
    served: bool
    variables: tuple[str, ...]
