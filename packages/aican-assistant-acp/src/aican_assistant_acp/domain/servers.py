import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_assistant.ports import ToolServer

SERVER_PREFIX: Final = "tool-"
OWN_SERVER: Final = "voice"
OWN_AFTER_A_STOP: Final = frozenset({"reply"})
OWN_SPEAKING: Final = frozenset({"reply", "end_session"})
SERVER: Final = "{server}"
NAME_PART: Final = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True, slots=True, kw_only=True)
class Named:
    name: str
    server: ToolServer


@dataclass(frozen=True, slots=True, kw_only=True)
class Unnamed:
    alias: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Shared:
    first: str
    second: str
    name: str


def server_name(alias: str) -> str:
    slug = "-".join(NAME_PART.findall(alias.casefold()))
    return f"{SERVER_PREFIX}{slug}" if slug else ""


def _clash(servers: tuple[ToolServer, ...]) -> Unnamed | Shared | None:
    owners: dict[str, str] = {}
    for server in servers:
        name = server_name(server.name)
        if not name:
            return Unnamed(alias=server.name)
        if name in owners:
            return Shared(first=owners[name], second=server.name, name=name)
        owners[name] = server.name
    return None


def named(servers: tuple[ToolServer, ...]) -> tuple[Named, ...] | Unnamed | Shared:
    clash = _clash(servers)
    if clash is not None:
        return clash
    return tuple(Named(name=server_name(server.name), server=server) for server in servers)


def title_prefix(pattern: str, name: str) -> str:
    return pattern.replace(SERVER, name)
