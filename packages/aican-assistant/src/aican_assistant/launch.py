import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Refusals:
    stop: str
    delegation: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    section: dict[str, object]
    servers: dict[str, Server]
    commands: tuple[str, ...]
    language: str
    refusals: Refusals
    log_file: str
    log_level: int
    scripts: str


def encoded(launch: Launch, /) -> str:
    return json.dumps(asdict(launch))
