from typing import TYPE_CHECKING, Final

from aican_tool_call.ports import Presence

from aican_tool_call_dbus.domain.actions import Method, MethodCall, destination_of, known

if TYPE_CHECKING:
    from aican_tool_call.ports import Action

OPEN_URI: Final = ("org.mpris.MediaPlayer2.Player", "OpenUri", "s")
OPEN: Final = ("org.freedesktop.Application", "Open", "asa{sv}")


def name_of(actions: tuple[Action, ...]) -> str | None:
    return next((name for name in map(destination_of, actions) if name is not None), None)


def instances_of(name: str, names: tuple[str, ...]) -> tuple[str, ...]:
    instance = f"{name}.instance"
    return tuple(sorted(each for each in names if each.startswith(instance)))


def presence_of(name: str, owners: tuple[tuple[str, str], ...], *, owner: str | None) -> Presence:
    strays = tuple(instance for instance, its in owners if its != owner)
    return Presence(name=name, running=owner is not None, strays=strays)


def _opener(methods: tuple[Method, ...], name: str | None, standard: tuple[str, str, str]) -> Method | None:
    wanted = (name, *standard, "")
    found = (
        each
        for each in methods
        if (each.destination, each.interface, each.member, each.signature, each.returns) == wanted
    )
    return next(found, None)


def opening(actions: tuple[Action, ...], uris: tuple[str, ...]) -> MethodCall | None:
    name = name_of(actions)
    methods = tuple(method for method in map(known, actions) if isinstance(method, Method))
    open_uri = _opener(methods, name, OPEN_URI)
    if open_uri is not None and len(uris) == 1:
        return MethodCall(method=open_uri, values=uris)
    open_all = _opener(methods, name, OPEN)
    return None if open_all is None else MethodCall(method=open_all, values=(list(uris), {}))
