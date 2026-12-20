from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_agent_output.ports import AgentOutput, Conversation

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator
    from contextlib import AbstractAsyncContextManager

    from aican_agent_output.ports import AgentOutputAdapter
    from aican_kernel.adapter import Section

BRICK: Final = "agent_output"
A_WHILE: Final = 0.2
LEFT_WITHIN: Final = 5.0
EARLIER: Final = "earlier"
ON: Final = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


async def _iterated(lines: tuple[str, ...]) -> AsyncGenerator[str]:
    for line in lines:
        await anyio.lowlevel.checkpoint()
        yield line


@asynccontextmanager
async def _read(lines: tuple[str, ...]) -> AsyncGenerator[AsyncIterator[str]]:
    async with aclosing(_iterated(lines)) as reading:
        yield reading


@dataclass(frozen=True, slots=True, kw_only=True)
class ScriptedFeed:
    past: tuple[str, ...]
    coming: tuple[str, ...]

    def live(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return _read(self.coming)

    def current(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return _read((*self.past, *self.coming))

    async def earlier(self, conversation: str, /) -> tuple[str, ...]:
        return self.past if conversation == EARLIER else ()

    async def conversations(self) -> tuple[Conversation, ...]:
        return (Conversation(name=EARLIER, directory="/work", updated_at=ON),)


FEED: Final = ScriptedFeed(past=("{}",), coming=("{}", "{}"))


def misshapen(output: object) -> list[str]:
    return [] if isinstance(output, AgentOutput) else ["what is opened does not fill the port"]


class AgentOutputConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, agent_output_adapter: AgentOutputAdapter) -> None:
        nothing_wrong(undescribed(agent_output_adapter))

    def test_the_settings_given_raise_no_problem(
        self, agent_output_adapter: AgentOutputAdapter, agent_output_section: Section
    ) -> None:
        nothing_wrong(problems(agent_output_adapter, agent_output_section))

    async def test_what_is_opened_has_the_shape_of_the_port(
        self, agent_output_adapter: AgentOutputAdapter, agent_output_section: Section
    ) -> None:
        async with agent_output_adapter.opened(agent_output_section, context(BRICK, agent_output_section)) as output:
            nothing_wrong(misshapen(output))

    async def test_an_output_that_follows_the_agent_ends_as_soon_as_it_is_left(
        self, agent_output_adapter: AgentOutputAdapter, agent_output_section: Section
    ) -> None:
        with anyio.fail_after(LEFT_WITHIN):
            async with agent_output_adapter.opened(
                agent_output_section, context(BRICK, agent_output_section)
            ) as output:
                with anyio.move_on_after(A_WHILE):
                    await output.follow(FEED)
