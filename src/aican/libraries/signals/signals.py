from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from signal import Signals

CAUGHT: Final = "SigCgt:"


def _caught_mask(status: str) -> int:
    return next((int(line.removeprefix(CAUGHT), 16) for line in status.splitlines() if line.startswith(CAUGHT)), 0)


def catches(pid: int, number: Signals) -> bool:
    try:
        status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
    except FileNotFoundError, ProcessLookupError:
        return False
    return bool(_caught_mask(status) >> (number - 1) & 1)
