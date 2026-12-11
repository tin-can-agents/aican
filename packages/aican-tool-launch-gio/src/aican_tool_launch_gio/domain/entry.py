from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_tool_launch.targets import Refused, given_targets

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_tool_launch.ports import Action

KIND: Final = "desktop-launch"
NONE: Final = 0
ONE: Final = 1
LIMITS: Final[Mapping[str, int | None]] = {"file": ONE, "uri": ONE, "files": None, "uris": None}


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopEntry:
    path: str
    limit: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAnEntry:
    pass


def entry_of(action: Action) -> DesktopEntry | NotAnEntry:
    path, targets = action.get("entry"), action.get("targets")
    if action.get("kind") != KIND or not isinstance(path, str):
        return NotAnEntry()
    if targets is None:
        return DesktopEntry(path=path, limit=NONE)
    if not isinstance(targets, str) or targets not in LIMITS:
        return NotAnEntry()
    return DesktopEntry(path=path, limit=LIMITS[targets])


def targets_of(entry: DesktopEntry, arguments: Mapping[str, object]) -> tuple[str, ...] | Refused:
    given = given_targets(arguments)
    if isinstance(given, Refused) or entry.limit is None or len(given) <= entry.limit:
        return given
    if entry.limit == NONE:
        return Refused(reason="this application is launched without files or addresses")
    return Refused(reason="this application takes one file or address at most")


def gio_argv(program: str, path: str, targets: tuple[str, ...]) -> tuple[str, ...]:
    return (program, "launch", path, *targets)
