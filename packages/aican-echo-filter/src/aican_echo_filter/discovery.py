from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_echo_filter.ports import EchoFilterAdapter

GROUP: Final = "aican.echo_filters"


def echo_filter_adapter(name: str, /) -> EchoFilterAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, EchoFilterAdapter)


def echo_filter_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
