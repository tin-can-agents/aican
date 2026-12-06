from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_transport.ports import TransportAdapter

GROUP: Final = "aican.transports"


def transport_adapter(name: str, /) -> TransportAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, TransportAdapter)


def transport_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
