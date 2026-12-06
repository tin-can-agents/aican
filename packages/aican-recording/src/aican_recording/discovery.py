from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_recording.ports import RecordingAdapter

GROUP: Final = "aican.recordings"


def recording_adapter(name: str, /) -> RecordingAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, RecordingAdapter)


def recording_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
