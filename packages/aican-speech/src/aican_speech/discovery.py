from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_speech.ports import SpeechAdapter

GROUP: Final = "aican.speeches"


def speech_adapter(name: str, /) -> SpeechAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, SpeechAdapter)


def speech_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
