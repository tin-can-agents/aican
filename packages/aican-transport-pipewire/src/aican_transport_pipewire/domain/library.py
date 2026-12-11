from typing import Final

_MARK: Final = "PipeWire"


def is_pipewire(version: str | None) -> bool:
    return version is not None and _MARK in version


def unfit(library: str, version: str | None) -> str:
    return f"{library} not found" if version is None else f"{library} is JACK {version}"
