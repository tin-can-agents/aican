from collections.abc import AsyncIterator
from pathlib import Path
from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.session_bus import running_bus
from aican_testing.tool_call_conformance import ToolCallConformance
from aican_tool_call.discovery import tool_call_adapter
from aican_tool_call_dbus.adapter import DbusToolCallAdapter


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


class TestConforms(ToolCallConformance, AdapterConformance):
    @pytest.fixture
    def tool_call_adapter(self, bus: str) -> DbusToolCallAdapter:
        return DbusToolCallAdapter(address=bus)

    @pytest.fixture
    def tool_call_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_call_adapter: DbusToolCallAdapter) -> DbusToolCallAdapter:
        return tool_call_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, tool_call_section: Section) -> Section:
        return tool_call_section


def test_the_adapter_is_found_by_the_name_dbus() -> None:
    assert isinstance(tool_call_adapter("dbus"), DbusToolCallAdapter)


def test_it_is_available_everywhere() -> None:
    assert DbusToolCallAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in DbusToolCallAdapter().problems({"timeout": 1.0, "volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in DbusToolCallAdapter().problems({"timeout": timeout})] == ["timeout"]


CALL: Final[dict[str, object]] = {
    "kind": "dbus-method",
    "destination": "org.example.App",
    "path": "/",
    "interface": "org.example.App",
    "member": "Ring",
    "signature": "",
    "returns": "",
}


def test_it_runs_a_call_on_the_session_bus() -> None:
    assert DbusToolCallAdapter().runs(CALL)


def test_it_does_not_run_a_launch() -> None:
    assert not DbusToolCallAdapter().runs({"kind": "desktop-launch", "entry": "/vlc.desktop", "targets": None})


def test_it_says_which_call_answers() -> None:
    assert [DbusToolCallAdapter().answers({**CALL, "returns": returns}) for returns in ("", "x")] == [False, True]


def test_it_tells_the_standards_of_the_media_players() -> None:
    assert {standard.domain for standard in DbusToolCallAdapter().standards} == {"media_player"}
