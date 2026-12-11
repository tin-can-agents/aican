import json
import logging
import os
import signal
from typing import TYPE_CHECKING, cast

import anyio

from aican_tool_sound_pipewire.domain.capture import created
from aican_tool_sound_pipewire.domain.holding import holds

if TYPE_CHECKING:
    from aican_tool_sound_pipewire.domain.capture import Capture

logger = logging.getLogger(__name__)


def _properties(argument: str) -> dict[str, object]:
    try:
        parsed = cast("object", json.loads(argument))
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): value for key, value in cast("dict[object, object]", parsed).items()}


def _arguments(cmdline: bytes) -> list[str]:
    return [part.decode(errors="replace") for part in cmdline.split(b"\0") if part]


async def _held_by(entry: anyio.Path, capture: Capture, uid: int) -> int | None:
    try:
        owner = (await entry.stat()).st_uid
        program, *arguments = _arguments(await (entry / "cmdline").read_bytes()) or [""]
    except OSError:
        return None
    return int(entry.name) if owner == uid and holds(capture, program, map(_properties, arguments)) else None


async def orphans(processes: anyio.Path, capture: Capture, uid: int) -> list[int]:
    held = [await _held_by(entry, capture, uid) async for entry in processes.iterdir() if entry.name.isdigit()]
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


async def ended(pid: int, *, grace: float, poll: float) -> None:
    _signal(pid, signal.SIGTERM)
    for _ in range(max(1, round(grace / poll))):
        if not _alive(pid):
            return
        await anyio.sleep(poll)
    _signal(pid, signal.SIGKILL)


async def stop_orphans(processes: anyio.Path, capture: Capture, uid: int, *, grace: float, poll: float) -> None:
    if not created(capture):
        return
    for pid in await orphans(processes, capture, uid):
        logger.warning("stopping the orphaned recorder %d, which holds an output of the bridge", pid)
        await ended(pid, grace=grace, poll=poll)
