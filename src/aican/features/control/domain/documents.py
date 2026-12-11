from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Publications:
    programs: Mapping[str, str]
    documents: Mapping[str, tuple[bytes, ...]]
