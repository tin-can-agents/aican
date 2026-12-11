from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_call_conformance import ToolCallConformance
from aican_tool_call.discovery import tool_call_adapter
from aican_tool_call.ports import Applications
from aican_tool_call_argv.adapter import ArgvToolCallAdapter

ACTION: Final[dict[str, object]] = {"kind": "argv", "argv": ["/usr/bin/gh", "pr", "list"]}


class TestConforms(ToolCallConformance, AdapterConformance):
    @pytest.fixture
    def tool_call_adapter(self) -> ArgvToolCallAdapter:
        return ArgvToolCallAdapter()

    @pytest.fixture
    def tool_call_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_call_adapter: ArgvToolCallAdapter) -> ArgvToolCallAdapter:
        return tool_call_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, tool_call_section: Section) -> Section:
        return tool_call_section


def test_the_adapter_is_found_by_the_name_argv() -> None:
    assert isinstance(tool_call_adapter("argv"), ArgvToolCallAdapter)


def test_it_is_available_everywhere() -> None:
    assert ArgvToolCallAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in ArgvToolCallAdapter().problems({"volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in ArgvToolCallAdapter().problems({"timeout": timeout})] == ["timeout"]


def test_it_runs_its_own_kind_of_command() -> None:
    assert ArgvToolCallAdapter().runs(ACTION)


def test_it_does_not_run_a_call_on_the_session_bus() -> None:
    assert not ArgvToolCallAdapter().runs({**ACTION, "kind": "dbus-method"})


def test_it_does_not_tell_which_command_answers() -> None:
    assert not ArgvToolCallAdapter().answers(ACTION)


def test_it_declares_no_standard() -> None:
    assert ArgvToolCallAdapter().standards == ()


def test_it_knows_no_application() -> None:
    assert not isinstance(ArgvToolCallAdapter(), Applications)
