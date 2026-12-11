import re
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

INFO: Final = re.compile(r"#EXTINF:\s*(-?\d+)[^,]*,\s*(.*)", re.IGNORECASE)
KEY: Final = re.compile(r"(File|Title|Length)(\d+)\s*=\s*(.*)", re.IGNORECASE)
SECONDS: Final = re.compile(r"\d+")
REMOTE: Final = re.compile(r"https?://", re.IGNORECASE)
SCHEME: Final = re.compile(r"[a-z][a-z0-9+.-]+:", re.IGNORECASE)
LOCAL: Final = re.compile(r"file:", re.IGNORECASE)


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    location: str
    title: str | None
    seconds: int

    @property
    def remote(self) -> bool:
        return REMOTE.match(self.location) is not None

    @property
    def live(self) -> bool:
        return self.remote and not self.seconds


def _lines(text: str) -> tuple[str, ...]:
    return tuple(line for line in map(str.strip, text.splitlines()) if line)


def _seconds(text: str | None) -> int:
    return int(text) if text is not None and SECONDS.fullmatch(text) else 0


def _m3u_entry(before: str, location: str) -> Entry:
    info = INFO.match(before)
    if info is None:
        return Entry(location=location, title=None, seconds=0)
    return Entry(location=location, title=info[2] or None, seconds=_seconds(info[1]))


def _told(line: str) -> bool:
    return not line.startswith("#") or INFO.match(line) is not None


def _m3u(text: str) -> tuple[Entry, ...]:
    lines = tuple(filter(_told, _lines(text)))
    return tuple(
        _m3u_entry(before, line) for before, line in pairwise((*lines[:1], *lines)) if not line.startswith("#")
    )


def _pls(text: str) -> tuple[Entry, ...]:
    keys = tuple(found for found in map(KEY.fullmatch, _lines(text)) if found is not None)
    values = {(found[1].lower(), int(found[2])): found[3] for found in keys}
    return tuple(
        Entry(
            location=location,
            title=values.get(("title", number)) or None,
            seconds=_seconds(values.get(("length", number))),
        )
        for (key, number), location in sorted(values.items())
        if key == "file"
    )


READERS: Final[Mapping[str, Callable[[str], tuple[Entry, ...]]]] = {".m3u": _m3u, ".m3u8": _m3u, ".pls": _pls}
SUFFIXES: Final = tuple(READERS)


def _readable(entry: Entry) -> bool:
    if not entry.location:
        return False
    return entry.remote or LOCAL.match(entry.location) is not None or SCHEME.match(entry.location) is None


def is_playlist(suffix: str) -> bool:
    return suffix.lower() in READERS


def entries(suffix: str, text: str) -> tuple[Entry, ...]:
    return tuple(filter(_readable, READERS[suffix.lower()](text)))
