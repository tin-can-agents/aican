from dataclasses import dataclass
from typing import Final

from aican_tool_description.tools import Presented

FROM_INTROSPECTION: Final = "from its D-Bus introspection, without starting it"


@dataclass(frozen=True, slots=True, kw_only=True)
class Application:
    alias: str
    name: str
    path: str | None
    descriptions: tuple[str, ...]
    desktop: str | None
    launch: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopFile:
    path: str
    content: bytes


def _ways(application: Application, launch: str) -> tuple[str, ...]:
    described = (f"described by {' and '.join(application.descriptions)}",) if application.descriptions else ()
    desktop = () if application.desktop is None else (f"launched from the desktop entry {application.desktop}",)
    launched = (
        (f"launched by the command {launch} followed by the paths or addresses it is given",)
        if application.launch
        else ()
    )
    return (f"the D-Bus name {application.name}", *described, *desktop, *launched)


def _drawing(application: Application) -> str:
    if not application.descriptions:
        return FROM_INTROSPECTION
    sources = "these descriptions" if application.desktop is None else "these descriptions and this entry"
    return f"from {sources}, without starting it nor asking it anything"


def presented(application: Application, launch: str) -> Presented:
    return Presented(ways=_ways(application, launch), drawing=_drawing(application))
