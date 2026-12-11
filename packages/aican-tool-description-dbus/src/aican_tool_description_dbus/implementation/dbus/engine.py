import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, assert_never, cast
from xml.etree import ElementTree as ET

import anyio
from aican_tool_description.commands import Command, Listed, Unlisted
from aican_tool_description.tools import Unreadable
from dbus_fast import DBusError, DBusFastError, Message, MessageFlag, MessageType, introspection
from dbus_fast.aio import MessageBus

from aican_tool_description_dbus.domain.dbus_commands import (
    Argument,
    DbusObject,
    Interface,
    Method,
    Property,
    dbus_commands,
)
from aican_tool_description_dbus.domain.desktop_entry import desktop_entry, launch_command
from aican_tool_description_dbus.domain.program_launch import program_launch_command

if TYPE_CHECKING:
    from aican_tool_description.commands import Listing

    from aican_tool_description_dbus.domain.application import Application, DesktopFile

LIVE: Final = "dbus"
DESCRIBED: Final = "dbus-description"
DOCSTRING: Final = "docstring"
INTROSPECTABLE: Final = "org.freedesktop.DBus.Introspectable"
NOT_RUNNING: Final = frozenset(
    {"org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner"}
)

type Docstrings = dict[tuple[str, str], str]


class Documents(Protocol):
    async def description(self, link: str, /) -> bytes | Unreadable: ...
    def desktop_file(self, desktop: str, /) -> DesktopFile | None: ...


class Source(Protocol):
    async def listing(self, application: Application, /) -> Listing: ...


class UnreadableDescriptionError(ValueError):
    def __init__(self, link: str, reason: object) -> None:
        super().__init__(f"{link}: {reason}")


def _docstrings(root: ET.Element) -> Docstrings:
    return {
        (interface.get("name", ""), member.get("name", "")): " ".join("".join(docstring.itertext()).split())
        for interface in root.iter("interface")
        for member in (*interface.iter("method"), *interface.iter("property"))
        for docstring in member.iter()
        if docstring.tag.rpartition("}")[2] == DOCSTRING
    }


def _interface(interface: introspection.Interface, docstrings: Docstrings) -> Interface:
    def described(member: str) -> str:
        return docstrings.get((interface.name, member), "")

    return Interface(
        name=interface.name,
        methods=tuple(
            Method(
                name=method.name,
                arguments=tuple(Argument(name=each.name, signature=each.type.signature) for each in method.in_args),
                returns=tuple(each.type.signature for each in method.out_args),
                description=described(method.name),
            )
            for method in interface.methods
        ),
        properties=tuple(
            Property(
                name=each.name, signature=each.signature, access=each.access.value, description=described(each.name)
            )
            for each in interface.properties
        ),
    )


def interfaces_of(link: str, content: bytes) -> tuple[Interface, ...]:
    try:
        text = content.decode()
        root = ET.fromstring(text)
        node = introspection.Node.parse(text)
    except (UnicodeDecodeError, ET.ParseError, DBusFastError, ValueError) as error:
        raise UnreadableDescriptionError(link, error) from error
    docstrings = _docstrings(root)
    return tuple(_interface(each, docstrings) for each in node.interfaces)


def _below(path: str, name: str) -> str:
    return f"{path.rstrip('/')}/{name}"


async def _introspect(bus: MessageBus, destination: str, path: str) -> introspection.Node:
    reply = await bus.call(
        Message(
            destination=destination,
            path=path,
            interface=INTROSPECTABLE,
            member="Introspect",
            flags=MessageFlag.NO_AUTOSTART,
        )
    )
    body = cast("list[object]", reply.body)
    if reply.message_type is MessageType.ERROR:
        raise DBusError(reply.error_name or "", str(body[0]) if body else "", reply)
    return introspection.Node.parse(str(body[0]))


@dataclass(frozen=True, slots=True, kw_only=True)
class Introspection:
    timeout: float
    largest: int
    address: str | None = None

    async def _objects(self, destination: str) -> tuple[DbusObject, ...]:
        bus = await MessageBus(bus_address=self.address).connect()
        try:
            objects: list[DbusObject] = []
            pending = ["/"]
            while pending and len(objects) < self.largest:
                path = pending.pop(0)
                node = await _introspect(bus, destination, path)
                objects.append(
                    DbusObject(path=path, interfaces=tuple(_interface(each, {}) for each in node.interfaces))
                )
                pending.extend(_below(path, child.name or "") for child in node.nodes)
            return tuple(objects)
        finally:
            bus.disconnect()

    async def listing(self, application: Application, /) -> Listing:
        try:
            with anyio.fail_after(self.timeout):
                objects = await self._objects(application.name)
        except TimeoutError:
            return Unlisted(source=LIVE, reason="no answer in time")
        except DBusError as error:
            reason = "not running" if error.type in NOT_RUNNING else f"refused: {error.type}"
            return Unlisted(source=LIVE, reason=reason)
        except (OSError, DBusFastError, ET.ParseError) as error:
            return Unlisted(source=LIVE, reason=f"bus unreachable or unreadable: {error}")
        return Listed(source=LIVE, commands=dbus_commands(application.name, objects), note="")


def _installed(program: str | None) -> bool:
    if program is None:
        return True
    return Path(program).is_file() if Path(program).is_absolute() else shutil.which(program) is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class Description:
    documents: Documents
    live: Source

    async def _described(self, application: Application, path: str) -> Listing:
        interfaces: list[Interface] = []
        for link in application.descriptions:
            content = await self.documents.description(link)
            if isinstance(content, Unreadable):
                return Unlisted(source=DESCRIBED, reason=f"unreadable: {content.reason}")
            try:
                interfaces.extend(interfaces_of(link, content))
            except UnreadableDescriptionError as error:
                return Unlisted(source=DESCRIBED, reason=f"not a D-Bus description: {error}")
        objects = (DbusObject(path=path, interfaces=tuple(interfaces)),)
        return Listed(source=DESCRIBED, commands=dbus_commands(application.name, objects), note="")

    def _launch(self, desktop: str) -> Command | str:
        found = self.documents.desktop_file(desktop)
        if found is None:
            return f"desktop entry {desktop} not found"
        entry = desktop_entry(found.content.decode(errors="replace"))
        if entry is None:
            return f"desktop entry {desktop} launches no application"
        if not _installed(entry.try_exec):
            return f"desktop entry {desktop} names a program that is not installed"
        return launch_command(entry, found.path)

    def _launch_of(self, application: Application) -> Command | str | None:
        if application.launch:
            program = application.launch[0]
            if not _installed(program):
                return f"the launch command names a program that is not installed: {program}"
            return program_launch_command(application.alias, application.launch)
        return None if application.desktop is None else self._launch(application.desktop)

    async def listing(self, application: Application, /) -> Listing:
        if application.path is None or not application.descriptions:
            listing = await self.live.listing(application)
        else:
            listing = await self._described(application, application.path)
        if isinstance(listing, Unlisted) or not listing.commands:
            return listing
        launch = self._launch_of(application)
        match launch:
            case None:
                return listing
            case str():
                return replace(listing, note=launch)
            case Command():
                return replace(listing, commands=(*listing.commands, launch))
            case _:
                assert_never(launch)
