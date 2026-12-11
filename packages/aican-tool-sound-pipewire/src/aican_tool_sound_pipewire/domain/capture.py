import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_tool_sound.audio import CHANNELS, RATE
from aican_tool_sound.entries import Entry

if TYPE_CHECKING:
    from collections.abc import Mapping

LOWEST_PRIORITY: Final = 1
DEATH_SIGNAL: Final = "SIGKILL"
CLASS: Final = "media.class"
NAME: Final = "node.name"
DESCRIPTION: Final = "node.description"
SINK: Final = "Audio/Sink"


@dataclass(frozen=True, slots=True, kw_only=True)
class Capture:
    guard: str
    program: str
    sink: str
    description: str
    targets: Mapping[Entry, str]
    latency: str


def sink_of(capture: Capture, entry: Entry) -> str:
    return f"{capture.sink}.{entry.value}"


def source_of(capture: Capture, entry: Entry) -> str:
    return capture.targets.get(entry) or sink_of(capture, entry)


def created(capture: Capture) -> frozenset[str]:
    return frozenset(sink_of(capture, entry) for entry in Entry if entry not in capture.targets)


def properties(capture: Capture, entry: Entry) -> dict[str, object]:
    description = f"{capture.description} {entry.value}"
    if entry in capture.targets:
        return {"stream.capture.sink": True, DESCRIPTION: description}
    return {
        CLASS: SINK,
        NAME: sink_of(capture, entry),
        DESCRIPTION: description,
        "priority.session": LOWEST_PRIORITY,
        "priority.driver": LOWEST_PRIORITY,
    }


def recorder(capture: Capture, entry: Entry) -> tuple[str, ...]:
    targeted = ("--target", capture.targets[entry]) if entry in capture.targets else ()
    return (
        capture.program,
        "--rate",
        str(RATE),
        "--channels",
        str(CHANNELS),
        "--format",
        "s16",
        "--latency",
        capture.latency,
        *targeted,
        "-P",
        json.dumps(properties(capture, entry)),
        "-",
    )


def command(capture: Capture, entry: Entry) -> tuple[str, ...]:
    return (capture.guard, "--pdeathsig", DEATH_SIGNAL, *recorder(capture, entry))
