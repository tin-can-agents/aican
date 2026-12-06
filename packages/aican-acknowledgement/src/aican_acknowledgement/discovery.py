from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_acknowledgement.ports import AcknowledgementAdapter

GROUP: Final = "aican.acknowledgements"


def acknowledgement_adapter(name: str, /) -> AcknowledgementAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, AcknowledgementAdapter)


def acknowledgement_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
