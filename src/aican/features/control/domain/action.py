from dataclasses import asdict, dataclass
from typing import Final, Literal


@dataclass(frozen=True, slots=True, kw_only=True)
class Argv:
    argv: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class McpTool:
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusMethod:
    destination: str
    path: str
    interface: str
    member: str
    signature: str
    returns: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusProperty:
    destination: str
    path: str
    interface: str
    property: str
    signature: str
    operation: Literal["get", "set"]


type Targets = Literal["file", "files", "uri", "uris"]


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopLaunch:
    entry: str
    targets: Targets | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramLaunch:
    argv: tuple[str, ...]


type Action = Argv | McpTool | DbusMethod | DbusProperty | DesktopLaunch | ProgramLaunch


KINDS: Final[dict[type[Action], str]] = {
    Argv: "argv",
    McpTool: "mcp-tool",
    DbusMethod: "dbus-method",
    DbusProperty: "dbus-property",
    DesktopLaunch: "desktop-launch",
    ProgramLaunch: "program-launch",
}


def document_of(action: Action) -> dict[str, object]:
    return {"kind": KINDS[type(action)], **asdict(action)}
