import shlex
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast, override

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_description.commands import Unlisted
from aican_tool_description.ports import Misdeclared, ToolDescription
from aican_tool_description.tools import Publications, ServedByTheBridge
from pydantic import ValidationError

from aican_tool_description_dbus.domain.application import presented
from aican_tool_description_dbus.implementation.documents.documents import HttpsFetch, LinkedDocuments
from aican_tool_description_dbus.settings import DbusKeys, DbusSettings, application_of

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_description.commands import Listing
    from aican_tool_description.ports import Keys
    from aican_tool_description.tools import Presented, Tool, Unreadable

    from aican_tool_description_dbus.domain.application import Application

INTROSPECTION: Final = "aican_tool_description_dbus.implementation.dbus.engine:Introspection"
DESCRIPTION: Final = "aican_tool_description_dbus.implementation.dbus.engine:Description"


class Source(Protocol):
    async def listing(self, application: Application, /) -> Listing: ...


class Publisher(Protocol):
    async def publications(self, application: Application, /) -> Publications | Unreadable: ...


def _problems(error: ValidationError) -> tuple[Problem, ...]:
    return tuple(
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolDescription(ToolDescription):
    source: Source
    publisher: Publisher

    @override
    async def commands(self, tool: Tool, /) -> Listing:
        application = application_of(tool.alias, tool.declared)
        if application is None:
            return Unlisted(source="dbus", reason="no D-Bus name declared")
        return await self.source.listing(application)

    @override
    async def publications(self, tool: Tool, /) -> Publications | Unreadable:
        application = application_of(tool.alias, tool.declared)
        if application is None:
            return Publications(programs={}, documents={})
        return await self.publisher.publications(application)


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusToolDescriptionAdapter:
    address: str | None = None

    @property
    def schema(self) -> Schema:
        return DbusSettings.model_json_schema()

    @property
    def tool_schema(self) -> Schema:
        return DbusKeys.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = DbusSettings.model_validate(dict(section))
        except ValidationError as error:
            return list(_problems(error))
        return []

    def declared(self, keys: Keys, /) -> Keys | Misdeclared:
        try:
            return DbusKeys.model_validate(dict(keys)).model_dump(mode="json", exclude_defaults=True)
        except ValidationError as error:
            return Misdeclared(problems=_problems(error))

    def presented(self, tool: Tool, /) -> Presented | None:
        application = application_of(tool.alias, tool.declared)
        return None if application is None else presented(application, shlex.join(application.launch))

    def access(self, tool: Tool, /) -> ServedByTheBridge | None:
        return None if application_of(tool.alias, tool.declared) is None else ServedByTheBridge(variables=())

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolDescription]:
        settings = DbusSettings.model_validate(dict(section))
        introspection = cast("Callable[..., Source]", await anyio.to_thread.run_sync(deferred, INTROSPECTION))
        description = cast("Callable[..., Source]", await anyio.to_thread.run_sync(deferred, DESCRIPTION))
        documents = LinkedDocuments(fetch=HttpsFetch(timeout=settings.timeout))
        live = introspection(timeout=settings.timeout, largest=settings.largest, address=self.address)
        yield DbusToolDescription(source=description(documents=documents, live=live), publisher=documents)
