from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_audio_source.ports import AudioSourceAdapter

GROUP: Final = "aican.audio_sources"


def audio_source_adapter(name: str, /) -> AudioSourceAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, AudioSourceAdapter)


def audio_source_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
