from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_tool_launch.ports import Failed, Launch, ToolLaunchAdapter
from aican_tool_launch.targets import Refused

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_tool_launch.ports import Action, Outcome

BRICK: Final = "tool_launch"
UNKNOWN: Final[Action] = {"kind": "nothing-any-adapter-launches"}
OPTION: Final = "--help"


def launch(action: Action) -> Launch:
    return Launch(action=action, targets=(), environment={})


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolLaunchAdapter) else ["the adapter does not fill the port"]


def claimed(adapter: ToolLaunchAdapter) -> list[str]:
    return ["the adapter says it launches a command of no known kind"] * adapter.runs(UNKNOWN)


def unclaimed(adapter: ToolLaunchAdapter, action: Action) -> list[str]:
    return [] if adapter.runs(action) else [f"the adapter does not say it launches {action}"]


def untargeted(adapter: ToolLaunchAdapter, action: Action) -> list[str]:
    targets = adapter.targets(action, {})
    return [] if targets == () else [f"a launch without targets is given {targets}"]


def passed_on(adapter: ToolLaunchAdapter, action: Action) -> list[str]:
    targets = adapter.targets(action, {"targets": [OPTION]})
    return [] if isinstance(targets, Refused) else [f"an option is taken for a target: {targets}"]


def unrefused(outcome: Outcome) -> list[str]:
    told = f"a command the adapter does not launch is not told as failed: {outcome}"
    return [] if isinstance(outcome, Failed) else [told]


class ToolLaunchConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, tool_launch_adapter: ToolLaunchAdapter) -> None:
        nothing_wrong(unfilled(tool_launch_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(self, tool_launch_adapter: ToolLaunchAdapter) -> None:
        nothing_wrong(undescribed(tool_launch_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_section: Section
    ) -> None:
        nothing_wrong(problems(tool_launch_adapter, tool_launch_section))

    async def test_only_the_commands_it_launches_are_said_to_be(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_action: Action
    ) -> None:
        nothing_wrong([*claimed(tool_launch_adapter), *unclaimed(tool_launch_adapter, tool_launch_action)])

    async def test_a_launch_may_have_no_target(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_action: Action
    ) -> None:
        nothing_wrong(untargeted(tool_launch_adapter, tool_launch_action))

    async def test_an_option_is_never_a_target(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_action: Action
    ) -> None:
        nothing_wrong(passed_on(tool_launch_adapter, tool_launch_action))

    async def test_a_command_it_does_not_launch_is_told_as_a_value(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_section: Section
    ) -> None:
        async with tool_launch_adapter.opened(tool_launch_section, context(BRICK, tool_launch_section)) as launcher:
            nothing_wrong(unrefused(await launcher.launch(launch(UNKNOWN))))

    async def test_an_adapter_whose_launch_is_cut_short_still_closes(
        self, tool_launch_adapter: ToolLaunchAdapter, tool_launch_section: Section
    ) -> None:
        await cut_short(
            tool_launch_adapter.opened(tool_launch_section, context(BRICK, tool_launch_section)),
            lambda launcher: launcher.launch(launch(UNKNOWN)),
        )
