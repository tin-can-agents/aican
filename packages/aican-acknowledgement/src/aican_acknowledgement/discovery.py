from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_acknowledgement.ports import AcknowledgementAdapter

GROUP: Final = "aican.acknowledgements"


def acknowledgement_adapter(name: str, /) -> AcknowledgementAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, AcknowledgementAdapter)


def acknowledgement_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
