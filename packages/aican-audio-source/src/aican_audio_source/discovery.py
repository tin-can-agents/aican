from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_audio_source.ports import AudioSourceAdapter

GROUP: Final = "aican.audio_sources"


def audio_source_adapter(name: str, /) -> AudioSourceAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, AudioSourceAdapter)


def audio_source_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
