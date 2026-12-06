from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_input_processor.ports import InputProcessorAdapter

GROUP: Final = "aican.input_processors"


def input_processor_adapter(name: str, /) -> InputProcessorAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, InputProcessorAdapter)


def input_processor_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
