from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio

if TYPE_CHECKING:
    from pathlib import Path

type Command = tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandFailed:
    command: Command
    reason: str


def literal(value: str) -> str:
    return value.replace("%", "%%")


def quoted(value: str) -> str:
    escaped = literal(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


async def _ran(command: Command) -> CommandFailed | None:
    try:
        done = await anyio.run_process(command, check=False)
    except OSError as error:
        return CommandFailed(command=command, reason=f"{error.strerror}")
    if done.returncode == 0:
        return None
    said = done.stderr.decode(errors="replace").strip()
    return CommandFailed(command=command, reason=said or f"exit status {done.returncode}")


async def _first_failure(*commands: Command) -> CommandFailed | None:
    for command in commands:
        failed = await _ran(command)
        if failed is not None:
            return failed
    return None


async def installed(path: Path, text: str) -> CommandFailed | None:
    await anyio.Path(path.parent).mkdir(parents=True, exist_ok=True)
    _ = await anyio.Path(path).write_text(text, encoding="utf-8")
    return await _first_failure(
        ("systemctl", "--user", "daemon-reload"),
        ("systemctl", "--user", "enable", path.name),
        ("loginctl", "enable-linger"),
    )


async def uninstalled(path: Path) -> CommandFailed | None:
    failed = await _ran(("systemctl", "--user", "disable", "--now", path.name))
    if failed is not None:
        return failed
    await anyio.Path(path).unlink(missing_ok=True)
    return await _ran(("systemctl", "--user", "daemon-reload"))


async def stopped(path: Path) -> CommandFailed | None:
    return await _ran(("systemctl", "--user", "stop", path.name))
