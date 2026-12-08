from typing import Final

type Readiness = bool | None

UNKNOWN: Final[Readiness] = None


def changes(was: Readiness, *, ready: bool) -> bool:
    return was is not ready
