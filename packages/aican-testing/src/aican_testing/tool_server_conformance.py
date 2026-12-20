from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_tool_server.ports import Answer, Command, Hints, ToolServerAdapter

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Section

BRICK: Final = "tool_server"
PLAY: Final = Command(
    name="play",
    title="Play",
    description="Plays what is queued",
    parameters={"type": "object", "properties": {}},
    hints=Hints(read_only=None, destructive=None, idempotent=None, open_world=None),
)


@dataclass(frozen=True, slots=True)
class Player:
    alias: str = "player"
    version: str = "1.0"
    instructions: str = "The commands of the player"
    called: list[tuple[str, Mapping[str, object]]] = field(default_factory=list[tuple[str, "Mapping[str, object]"]])

    def commands(self) -> tuple[Command, ...]:
        return (PLAY,)

    async def call(self, name: str, arguments: Mapping[str, object], /) -> Answer:
        self.called.append((name, arguments))
        return Answer(text="done", failed=False)


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolServerAdapter) else ["the adapter does not fill the port"]


def called_unasked(player: Player) -> list[str]:
    return [f"the command {name} was called though nobody asked" for name, _ in player.called]


class ToolServerConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, tool_server_adapter: ToolServerAdapter) -> None:
        nothing_wrong(unfilled(tool_server_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(self, tool_server_adapter: ToolServerAdapter) -> None:
        nothing_wrong(undescribed(tool_server_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, tool_server_adapter: ToolServerAdapter, tool_server_section: Section
    ) -> None:
        nothing_wrong(problems(tool_server_adapter, tool_server_section))

    async def test_a_server_cut_short_called_nothing_and_still_closes(
        self, tool_server_adapter: ToolServerAdapter, tool_server_section: Section
    ) -> None:
        player = Player()
        await cut_short(
            tool_server_adapter.opened(tool_server_section, context(BRICK, tool_server_section)),
            lambda server: server.serve(player),
        )
        nothing_wrong(called_unasked(player))
