from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_local_control.ports import LocalControlAdapter

GROUP: Final = "aican.local_controls"


def local_control_adapter(name: str, /) -> LocalControlAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, LocalControlAdapter)


def local_control_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
