from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_turn_detector.ports import TurnDetectorAdapter

GROUP: Final = "aican.turn_detectors"


def turn_detector_adapter(name: str, /) -> TurnDetectorAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, TurnDetectorAdapter)


def turn_detector_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
