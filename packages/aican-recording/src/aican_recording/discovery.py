from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_recording.ports import RecordingAdapter

GROUP: Final = "aican.recordings"


def recording_adapter(name: str, /) -> RecordingAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, RecordingAdapter)


def recording_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
