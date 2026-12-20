from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_assistant_acp.domain.agent import Agent, Launch
from aican_assistant_acp.domain.session import UnsaidLimit
from aican_assistant_acp.implementation.acp.stop import Stop
from aican_assistant_acp.implementation.file.saved_session import SavedSession
from aican_assistant_acp.implementation.file.state import session_file_of
from aican_assistant_acp.settings import AcpSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

    from aican_assistant.ports import AssistantPeer, Bridge, Converse
    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_assistant_acp.implementation.acp.engine:served"
RELOADABLE: Final = frozenset({"unanswered_after", "unsaid_ratio", "unsaid_floor"})


class _Served(Protocol):
    async def __call__(
        self, launch: Launch, stop: Stop, context: Context, bridge: Bridge, converse: Converse, /
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class SectionUnsaidLimits:
    context: Context

    def current(self) -> UnsaidLimit:
        settings = AcpSettings.model_validate(dict(self.context.section()))
        return UnsaidLimit(ratio=settings.unsaid_ratio, floor=settings.unsaid_floor)


@dataclass(frozen=True, slots=True, kw_only=True)
class AcpPeer:
    launch: Launch
    stop: Stop
    context: Context
    served: _Served

    @property
    def unanswered_after(self) -> float:
        return AcpSettings.model_validate(dict(self.context.section())).unanswered_after

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.assistant.command": self.launch.agent.command}

    @property
    def tool_refusal(self) -> Stop:
        return self.stop

    async def serve(self, bridge: Bridge, converse: Converse, /) -> None:
        await self.served(self.launch, self.stop, self.context, bridge, converse)


def agent_of(settings: AcpSettings) -> Agent:
    return Agent(
        command=settings.command,
        args=settings.args,
        environment=dict(settings.environment),
        inherited=settings.inherited,
        directory=str(settings.directory),
        tool_title=settings.tool_title,
        tool_meta=dict(settings.tool_meta),
        foreground_limit=settings.foreground_limit,
        session_meta=dict(settings.session_meta),
        relaunches=settings.relaunches,
        relaunch_after=settings.relaunch_after,
    )


@dataclass(frozen=True, slots=True)
class AcpAssistantAdapter:
    @property
    def schema(self) -> Schema:
        return AcpSettings.model_json_schema()

    @property
    def reloadable(self) -> frozenset[str]:
        return RELOADABLE

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = AcpSettings.model_validate(dict(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[AssistantPeer]:
        served = cast("_Served", await anyio.to_thread.run_sync(deferred, ENGINE))
        settings = AcpSettings.model_validate(dict(section))
        yield AcpPeer(
            launch=Launch(
                agent=agent_of(settings),
                saved=SavedSession(session_file_of(settings.chosen_session_file)),
                unsaid=SectionUnsaidLimits(context),
            ),
            stop=Stop(),
            context=context,
            served=served,
        )
