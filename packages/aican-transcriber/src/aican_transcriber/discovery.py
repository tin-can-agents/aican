from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_transcriber.ports import TranscriberAdapter

GROUP: Final = "aican.transcribers"


def transcriber_adapter(name: str, /) -> TranscriberAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, TranscriberAdapter)


def transcriber_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
