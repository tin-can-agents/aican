from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_voice_detector.ports import VoiceDetectorAdapter

GROUP: Final = "aican.voice_detectors"


def voice_detector_adapter(name: str, /) -> VoiceDetectorAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, VoiceDetectorAdapter)


def voice_detector_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
