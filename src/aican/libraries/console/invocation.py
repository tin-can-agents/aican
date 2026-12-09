from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path
    from typing import TextIO


@dataclass(frozen=True, slots=True, kw_only=True)
class Terminal:
    incoming: TextIO
    outgoing: TextIO


@dataclass(frozen=True, slots=True, kw_only=True)
class Invocation:
    config: Path
    terminal: Terminal
