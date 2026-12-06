from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_speech.ports import SpeechAdapter

GROUP: Final = "aican.speeches"


def speech_adapter(name: str, /) -> SpeechAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, SpeechAdapter)


def speech_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
