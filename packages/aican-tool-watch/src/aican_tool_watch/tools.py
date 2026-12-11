from collections.abc import Mapping
from dataclasses import dataclass

type Action = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    alias: str
    actions: tuple[Action, ...]
