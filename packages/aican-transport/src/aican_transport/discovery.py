from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_transport.ports import TransportAdapter

GROUP: Final = "aican.transports"


def transport_adapter(name: str, /) -> TransportAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, TransportAdapter)


def transport_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
