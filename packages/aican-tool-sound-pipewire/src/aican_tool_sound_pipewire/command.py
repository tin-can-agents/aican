import json
from typing import TYPE_CHECKING, Final

from aican_tool_sound.audio import CHANNELS, RATE
from aican_tool_sound.entries import Entry

if TYPE_CHECKING:
    from aican_tool_sound_pipewire.settings import PipeWireSettings

LOWEST_PRIORITY: Final = 1
SETPRIV: Final = "setpriv"
DEATH_SIGNAL: Final = "SIGKILL"


def sink_of(settings: PipeWireSettings, entry: Entry) -> str:
    return f"{settings.sink}.{entry.value}"


def target_of(settings: PipeWireSettings, entry: Entry) -> str | None:
    return settings.targets.get(entry.value)


def created(settings: PipeWireSettings) -> frozenset[str]:
    return frozenset(sink_of(settings, entry) for entry in Entry if target_of(settings, entry) is None)


def properties(settings: PipeWireSettings, entry: Entry) -> dict[str, object]:
    description = f"{settings.description} {entry.value}"
    if target_of(settings, entry) is None:
        return {
            "media.class": "Audio/Sink",
            "node.name": sink_of(settings, entry),
            "node.description": description,
            "priority.session": LOWEST_PRIORITY,
            "priority.driver": LOWEST_PRIORITY,
        }
    return {"stream.capture.sink": True, "node.description": description}


def recorder(settings: PipeWireSettings, entry: Entry) -> tuple[str, ...]:
    target = target_of(settings, entry)
    targeted = () if target is None else ("--target", target)
    return (
        settings.program,
        "--rate",
        str(RATE),
        "--channels",
        str(CHANNELS),
        "--format",
        "s16",
        "--latency",
        settings.latency,
        *targeted,
        "-P",
        json.dumps(properties(settings, entry)),
        "-",
    )


def command(settings: PipeWireSettings, entry: Entry) -> tuple[str, ...]:
    return (SETPRIV, "--pdeathsig", DEATH_SIGNAL, *recorder(settings, entry))
