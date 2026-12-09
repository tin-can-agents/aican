from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_turn_detector.ports import TurnDetectorAdapter

GROUP: Final = "aican.turn_detectors"


def turn_detector_adapter(name: str, /) -> TurnDetectorAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, TurnDetectorAdapter)


def turn_detector_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
