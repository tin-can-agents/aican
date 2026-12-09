from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_echo_filter.ports import EchoFilterAdapter

GROUP: Final = "aican.echo_filters"


def echo_filter_adapter(name: str, /) -> EchoFilterAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, EchoFilterAdapter)


def echo_filter_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
