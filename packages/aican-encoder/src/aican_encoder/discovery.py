from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_encoder.ports import EncoderAdapter

GROUP: Final = "aican.encoders"


def encoder_adapter(name: str, /) -> EncoderAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, EncoderAdapter)


def encoder_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
