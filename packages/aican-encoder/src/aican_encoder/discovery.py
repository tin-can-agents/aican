from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_encoder.ports import EncoderAdapter

GROUP: Final = "aican.encoders"


def encoder_adapter(name: str, /) -> EncoderAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, EncoderAdapter)


def encoder_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
