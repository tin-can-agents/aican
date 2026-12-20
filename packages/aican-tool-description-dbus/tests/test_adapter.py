from collections.abc import AsyncIterator
from pathlib import Path
from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.session_bus import running_bus
from aican_testing.tool_description_conformance import ToolDescriptionConformance
from aican_tool_description.commands import Unlisted
from aican_tool_description.discovery import tool_description_adapter
from aican_tool_description.ports import Misdeclared
from aican_tool_description.tools import Publications, ServedByTheBridge, Tool
from aican_tool_description_dbus.adapter import DbusToolDescriptionAdapter

ADAPTER: Final = DbusToolDescriptionAdapter()
KEYS: Final[dict[str, object]] = {"dbus": "org.mpris.MediaPlayer2.vlc", "launch": ["cvlc", "--play now"]}
VLC: Final = Tool(alias="VLC", command=None, declared=KEYS)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


class TestTheDbusToolDescriptionConforms(ToolDescriptionConformance, AdapterConformance):
    @pytest.fixture
    def tool_description_adapter(self) -> DbusToolDescriptionAdapter:
        return DbusToolDescriptionAdapter()

    @pytest.fixture
    def tool_description_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_description_adapter: DbusToolDescriptionAdapter) -> DbusToolDescriptionAdapter:
        return tool_description_adapter

    @pytest.fixture
    def section(self, tool_description_section: Section) -> Section:
        return tool_description_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_adapter_is_found_by_the_name_dbus() -> None:
    assert isinstance(tool_description_adapter("dbus"), DbusToolDescriptionAdapter)


def test_it_is_available_everywhere() -> None:
    assert DbusToolDescriptionAdapter().available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in DbusToolDescriptionAdapter().problems({"volume": 1})] == ["volume"]


@pytest.mark.parametrize("timeout", [0, -1.0, "soon"])
def test_a_timeout_that_is_no_duration_is_refused(timeout: object) -> None:
    assert [each.detail for each in DbusToolDescriptionAdapter().problems({"timeout": timeout})] == ["timeout"]


def test_an_application_is_declared_as_it_is() -> None:
    assert ADAPTER.declared(KEYS) == KEYS


def test_what_is_left_empty_is_not_declared() -> None:
    assert ADAPTER.declared({**KEYS, "dbus_description": []}) == KEYS


def test_an_application_misdeclared_says_which_key() -> None:
    answer = ADAPTER.declared({"dbus": "vlc"})
    assert isinstance(answer, Misdeclared)
    assert [each.detail for each in answer.problems] == ["dbus"]


def test_the_keys_it_reads_are_described() -> None:
    properties = str(ADAPTER.tool_schema["properties"])
    assert [
        key for key in ("dbus", "dbus_path", "dbus_description", "desktop", "launch") if key not in properties
    ] == []


def test_an_application_is_presented_with_the_command_that_launches_it() -> None:
    presented = ADAPTER.presented(VLC)
    assert presented is not None
    assert presented.ways[1] == (
        "launched by the command cvlc '--play now' followed by the paths or addresses it is given"
    )


def test_an_application_is_served_by_the_bridge() -> None:
    assert ADAPTER.access(VLC) == ServedByTheBridge(variables=())


@pytest.mark.anyio
async def test_an_application_that_does_not_run_is_not_described(bus: str) -> None:
    async with DbusToolDescriptionAdapter(address=bus).opened({}, context("tool_description", {})) as description:
        listing = await description.commands(VLC)
    assert listing == Unlisted(source="dbus", reason="not running")


@pytest.mark.anyio
async def test_a_tool_without_a_d_bus_name_is_not_described() -> None:
    async with ADAPTER.opened({}, context("tool_description", {})) as description:
        listing = await description.commands(Tool(alias="gh", command="gh", declared={}))
    assert listing == Unlisted(source="dbus", reason="no D-Bus name declared")


@pytest.mark.anyio
async def test_an_application_publishes_the_program_that_launches_it() -> None:
    async with ADAPTER.opened({}, context("tool_description", {})) as description:
        publications = await description.publications(VLC)
    assert publications == Publications(programs={"launch": "cvlc"}, documents={"description": (), "desktop": ()})
