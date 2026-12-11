from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_tool_watch.tools import Action, Tool

KINDS: Final = frozenset({"dbus-method", "dbus-property"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Activity:
    interface: str
    member: str
    active: str


ACTIVITIES: Final = (Activity(interface="org.mpris.MediaPlayer2.Player", member="PlaybackStatus", active="Playing"),)


@dataclass(frozen=True, slots=True, kw_only=True)
class Watched:
    alias: str
    destination: str
    path: str
    activity: Activity | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Followed:
    tool: Watched
    name: str
    owner: str
    told: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadStatus:
    name: str
    path: str
    activity: Activity
    fresh: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _Place:
    destination: str
    path: str
    interface: str


type AllFollowed = tuple[Followed, ...]


def _place(action: Action) -> _Place | None:
    if action.get("kind") not in KINDS:
        return None
    destination, path, interface = action.get("destination"), action.get("path"), action.get("interface")
    if not (isinstance(destination, str) and isinstance(path, str) and isinstance(interface, str)):
        return None
    return _Place(destination=destination, path=path, interface=interface)


def _activity(place: _Place) -> Activity | None:
    return next((activity for activity in ACTIVITIES if activity.interface == place.interface), None)


def watched_of(tool: Tool) -> Watched | None:
    places = [place for place in map(_place, tool.actions) if place is not None]
    if not places:
        return None
    place = next((each for each in places if _activity(each) is not None), places[0])
    return Watched(alias=tool.alias, destination=place.destination, path=place.path, activity=_activity(place))


def watched_tools(tools: tuple[Tool, ...]) -> tuple[Watched, ...]:
    return tuple(watched for watched in map(watched_of, tools) if watched is not None)


def tool_named(tools: tuple[Watched, ...], name: str) -> Watched | None:
    return next((tool for tool in tools if name == tool.destination or name.startswith(f"{tool.destination}.")), None)


def owned(followed: AllFollowed, tool: Watched, name: str, owner: str) -> AllFollowed:
    others = gone(followed, name)
    return (*others, Followed(tool=tool, name=name, owner=owner, told=False))


def gone(followed: AllFollowed, name: str) -> AllFollowed:
    return tuple(each for each in followed if each.name != name)


def reads_of(tool: Watched, name: str, *, fresh: bool) -> tuple[ReadStatus, ...]:
    if tool.activity is None:
        return ()
    return (ReadStatus(name=name, path=tool.path, activity=tool.activity, fresh=fresh),)


def untold(followed: AllFollowed, name: str) -> Followed | None:
    return next((each for each in followed if each.name == name and not each.told), None)


def signalled(followed: AllFollowed, owner: str, path: str, interface: str) -> AllFollowed:
    return tuple(
        each
        for each in followed
        if each.tool.activity is not None
        and (each.owner, each.tool.path, each.tool.activity.interface) == (owner, path, interface)
    )


def told(followed: AllFollowed, names: frozenset[str]) -> AllFollowed:
    return tuple(replace(each, told=True) if each.name in names else each for each in followed)


def plays(followed: Followed, status: str) -> bool:
    activity = followed.tool.activity
    return activity is not None and status == activity.active
