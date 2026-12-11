import sysconfig
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast, override
from urllib.parse import urljoin

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from aican_tool_description.commands import Listed, Unlisted
from aican_tool_description.ports import Misdeclared, ToolDescription
from aican_tool_description.tools import Presented, Publications, ServedByTheBridge, Unreadable
from pydantic import ValidationError

from aican_tool_description_openapi.domain.document import Refused, offered
from aican_tool_description_openapi.domain.service import arguments_of, presented, variables_of
from aican_tool_description_openapi.implementation.document.link import LinkedDocument, Unread
from aican_tool_description_openapi.settings import OpenapiKeys, OpenapiSettings, service_of

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping

    from aican_kernel.adapter import Context, Schema, Section
    from aican_tool_description.commands import Command, Json, Listing
    from aican_tool_description.ports import Keys
    from aican_tool_description.tools import Tool

    from aican_tool_description_openapi.domain.document import Offered
    from aican_tool_description_openapi.domain.service import Service

    type Lister = Callable[[Offered, Mapping[str, Json]], Awaitable[tuple[Command, ...] | str]]

ENGINE: Final = "aican_tool_description_openapi.implementation.fastmcp.engine:listed"
SERVE: Final = "aican-serve-openapi"
SOURCE: Final = "openapi"


def _problems(error: ValidationError) -> tuple[Problem, ...]:
    return tuple(
        Problem(
            category=Category.COULD_NOT_START,
            message=detail["msg"],
            detail=".".join(str(part) for part in detail["loc"]),
        )
        for detail in error.errors(include_url=False, include_input=False, include_context=False)
    )


def _action(service: Service) -> dict[str, Json]:
    return {
        "command": str(Path(sysconfig.get_path("scripts")) / SERVE),
        "args": list(arguments_of(service)),
        "environment": list(variables_of(service)),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenapiDescription(ToolDescription):
    documents: LinkedDocument
    listed: Lister

    @override
    async def commands(self, tool: Tool, /) -> Listing:
        service = service_of(tool.declared)
        if service is None:
            return Unlisted(source=SOURCE, reason="no web service declared")
        document = await self.documents.document(service.description)
        if isinstance(document, Unread):
            return Unlisted(source=SOURCE, reason=document.reason)
        offer = offered(document, service, urljoin)
        if isinstance(offer, Refused):
            return Unlisted(source=SOURCE, reason=offer.reason)
        commands = await self.listed(offer, _action(service))
        if isinstance(commands, str):
            return Unlisted(source=SOURCE, reason=commands)
        return Listed(source=SOURCE, commands=commands, note="")

    @override
    async def publications(self, tool: Tool, /) -> Publications | Unreadable:
        service = service_of(tool.declared)
        if service is None:
            return Publications(programs={}, documents={})
        content = await self.documents.content(service.description)
        if isinstance(content, Unread):
            return Unreadable(reason=content.reason)
        return Publications(programs={}, documents={SOURCE: (content,)})


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenapiToolDescriptionAdapter:
    @property
    def schema(self) -> Schema:
        return OpenapiSettings.model_json_schema()

    @property
    def tool_schema(self) -> Schema:
        return OpenapiKeys.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = OpenapiSettings.model_validate(dict(section))
        except ValidationError as error:
            return list(_problems(error))
        return []

    def declared(self, keys: Keys, /) -> Keys | Misdeclared:
        try:
            return OpenapiKeys.model_validate(dict(keys)).model_dump(mode="json", exclude_defaults=True)
        except ValidationError as error:
            return Misdeclared(problems=_problems(error))

    def presented(self, tool: Tool, /) -> Presented | None:
        service = service_of(tool.declared)
        return None if service is None else Presented(ways=(presented(service),), drawing=None)

    def access(self, tool: Tool, /) -> ServedByTheBridge | None:
        service = service_of(tool.declared)
        return None if service is None else ServedByTheBridge(variables=variables_of(service))

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[ToolDescription]:
        settings = OpenapiSettings.model_validate(dict(section))
        listed = cast("Lister", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield OpenapiDescription(documents=LinkedDocument(timeout=settings.timeout), listed=listed)
