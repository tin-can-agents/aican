from typing import TYPE_CHECKING

from aican_tool_sound_pipewire.domain.capture import CLASS, NAME, SINK, created

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from aican_tool_sound_pipewire.domain.capture import Capture


def _file_name(program: str) -> str:
    return program.rpartition("/")[2]


def _is_sink(properties: Mapping[str, object], sinks: frozenset[str]) -> bool:
    name = properties.get(NAME)
    return isinstance(name, str) and name in sinks and properties.get(CLASS) == SINK


def holds(capture: Capture, program: str, described: Iterable[Mapping[str, object]]) -> bool:
    sinks = created(capture)
    return _file_name(program) == _file_name(capture.program) and any(
        _is_sink(properties, sinks) for properties in described
    )
