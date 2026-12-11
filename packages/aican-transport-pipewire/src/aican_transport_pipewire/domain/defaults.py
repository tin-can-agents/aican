import re
from typing import Final

DIRECTIONS: Final = {"source": "capture", "sink": "playback"}
_ANNOUNCED: Final = re.compile(r"(?:update|remove): id:0 key:'default\.audio\.(source|sink)'(.*)")


def announced(line: str) -> tuple[str, str] | None:
    found = _ANNOUNCED.fullmatch(line)
    return None if found is None else (DIRECTIONS[found[1]], found[2])
