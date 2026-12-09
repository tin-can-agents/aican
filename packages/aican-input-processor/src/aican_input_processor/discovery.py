from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_input_processor.ports import InputProcessorAdapter

GROUP: Final = "aican.input_processors"


def input_processor_adapter(name: str, /) -> InputProcessorAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, InputProcessorAdapter)


def input_processor_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
