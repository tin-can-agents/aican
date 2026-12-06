from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_voice_detector.ports import VoiceDetectorAdapter

GROUP: Final = "aican.voice_detectors"


def voice_detector_adapter(name: str, /) -> VoiceDetectorAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, VoiceDetectorAdapter)


def voice_detector_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
