import json
from typing import TYPE_CHECKING, Final

from aican_tool_sound.audio import CHANNELS, RATE

if TYPE_CHECKING:
    from aican_tool_sound_pipewire.settings import PipeWireSettings

LOWEST_PRIORITY: Final = 1
SETPRIV: Final = "setpriv"
DEATH_SIGNAL: Final = "SIGKILL"


def properties(settings: PipeWireSettings) -> dict[str, object]:
    if settings.target is None:
        return {
            "media.class": "Audio/Sink",
            "node.name": settings.sink,
            "node.description": settings.description,
            "priority.session": LOWEST_PRIORITY,
            "priority.driver": LOWEST_PRIORITY,
        }
    return {"stream.capture.sink": True, "node.description": settings.description}


def recorder(settings: PipeWireSettings) -> tuple[str, ...]:
    target = () if settings.target is None else ("--target", settings.target)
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
        *target,
        "-P",
        json.dumps(properties(settings)),
        "-",
    )


def command(settings: PipeWireSettings) -> tuple[str, ...]:
    return (SETPRIV, "--pdeathsig", DEATH_SIGNAL, *recorder(settings))
