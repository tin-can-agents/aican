import ctypes
from typing import Final, cast

LIBRARY: Final = "libjack.so.0"
_MARK: Final = "PipeWire"


def jack_version(library: str) -> str | None:
    try:
        loaded = ctypes.CDLL(library)
    except OSError:
        return None
    read = ctypes.CFUNCTYPE(ctypes.c_char_p)(("jack_get_version_string", loaded))
    return cast("bytes", read()).decode()


def is_pipewire(version: str | None) -> bool:
    return version is not None and _MARK in version
