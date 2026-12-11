from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_launch_conformance import ToolLaunchConformance
from aican_tool_launch.discovery import tool_launch_adapter
from aican_tool_launch.ports import Action
from aican_tool_launch.targets import Refused
from aican_tool_launch_gio.adapter import GioToolLaunchAdapter

ACTION: Final[Action] = {"kind": "desktop-launch", "entry": "/vlc.desktop", "targets": "uris"}


class TestTheGioToolLaunchConforms(ToolLaunchConformance, AdapterConformance):
    @pytest.fixture
    def tool_launch_adapter(self) -> GioToolLaunchAdapter:
        return GioToolLaunchAdapter()

    @pytest.fixture
    def tool_launch_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def tool_launch_action(self) -> Action:
        return ACTION

    @pytest.fixture
    def adapter(self, tool_launch_adapter: GioToolLaunchAdapter) -> GioToolLaunchAdapter:
        return tool_launch_adapter

    @pytest.fixture
    def section(self, tool_launch_section: Section) -> Section:
        return tool_launch_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_adapter_is_found_by_the_name_gio() -> None:
    assert isinstance(tool_launch_adapter("gio"), GioToolLaunchAdapter)


def test_it_is_available_everywhere() -> None:
    assert GioToolLaunchAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in GioToolLaunchAdapter().problems({"volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in GioToolLaunchAdapter().problems({"timeout": timeout})] == ["timeout"]


def test_the_targets_given_are_taken() -> None:
    assert GioToolLaunchAdapter().targets(ACTION, {"targets": ["/a.ogg"]}) == ("/a.ogg",)


def test_a_command_that_is_no_desktop_entry_takes_no_target() -> None:
    assert GioToolLaunchAdapter().targets({"kind": "program-launch", "argv": ["vlc"]}, {}) == Refused(
        reason="this command launches no desktop entry"
    )
