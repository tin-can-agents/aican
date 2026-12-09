import json
import os
import signal
from pathlib import PurePath
from typing import TYPE_CHECKING, Final, cast

import anyio

from aican_tool_sound_pipewire.command import created

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aican_tool_sound_pipewire.settings import PipeWireSettings

NAME: Final = "node.name"
CLASS: Final = "media.class"
SINK: Final = "Audio/Sink"
POLL: Final = 0.05


def _properties(argument: str) -> dict[str, object]:
    try:
        parsed = cast("object", json.loads(argument))
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): value for key, value in cast("dict[object, object]", parsed).items()}


def _named(name: object, sinks: frozenset[str]) -> bool:
    return isinstance(name, str) and name in sinks


def holds(arguments: Sequence[str], settings: PipeWireSettings) -> bool:
    if not arguments or PurePath(arguments[0]).name != PurePath(settings.program).name:
        return False
    sinks = created(settings)
    return any(
        _named(properties.get(NAME), sinks) and properties.get(CLASS) == SINK
        for properties in map(_properties, arguments[1:])
    )


def _arguments(cmdline: bytes) -> list[str]:
    return [part.decode(errors="replace") for part in cmdline.split(b"\0") if part]


async def _held_by(entry: anyio.Path, settings: PipeWireSettings, uid: int) -> int | None:
    try:
        owner = (await entry.stat()).st_uid
        arguments = _arguments(await (entry / "cmdline").read_bytes())
    except OSError:
        return None
    return int(entry.name) if owner == uid and holds(arguments, settings) else None


async def orphans(processes: anyio.Path, settings: PipeWireSettings, uid: int) -> list[int]:
    held = [await _held_by(entry, settings, uid) async for entry in processes.iterdir() if entry.name.isdigit()]
    return [pid for pid in held if pid is not None]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _signal(pid: int, number: signal.Signals) -> None:
    try:
        os.kill(pid, number)
    except OSError:
        return


async def ended(pid: int, grace: float) -> None:
    _signal(pid, signal.SIGTERM)
    for _ in range(max(1, round(grace / POLL))):
        if not _alive(pid):
            return
        await anyio.sleep(POLL)
    _signal(pid, signal.SIGKILL)
