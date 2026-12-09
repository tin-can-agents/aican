from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_local_control.ports import LocalControlAdapter

GROUP: Final = "aican.local_controls"


def local_control_adapter(name: str, /) -> LocalControlAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, LocalControlAdapter)


def local_control_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
