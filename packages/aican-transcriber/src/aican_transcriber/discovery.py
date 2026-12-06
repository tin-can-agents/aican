from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_transcriber.ports import TranscriberAdapter

GROUP: Final = "aican.transcribers"


def transcriber_adapter(name: str, /) -> TranscriberAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, TranscriberAdapter)


def transcriber_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
