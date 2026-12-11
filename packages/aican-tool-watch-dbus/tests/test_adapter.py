from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.session_bus import running_bus
from aican_testing.tool_watch_conformance import ToolWatchConformance
from aican_tool_watch_dbus.adapter import DbusToolWatchAdapter


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


class TestConforms(ToolWatchConformance, AdapterConformance):
    @pytest.fixture
    def tool_watch_adapter(self, bus: str) -> DbusToolWatchAdapter:
        return DbusToolWatchAdapter(address=bus)

    @pytest.fixture
    def tool_watch_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, tool_watch_adapter: DbusToolWatchAdapter) -> DbusToolWatchAdapter:
        return tool_watch_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, tool_watch_section: Section) -> Section:
        return tool_watch_section


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [(each.detail, each.category) for each in DbusToolWatchAdapter().problems({"volume": 1})] == [
        ("volume", Category.COULD_NOT_START)
    ]


def test_it_is_available_everywhere() -> None:
    assert DbusToolWatchAdapter().available()


@pytest.mark.anyio
async def test_a_session_bus_out_of_reach_cannot_be_opened(tmp_path: Path) -> None:
    adapter = DbusToolWatchAdapter(address=f"unix:path={tmp_path / 'none'}")
    with pytest.raises(OSError, match=r"none|No such file"):
        async with adapter.opened({}, context("tool_watch")):
            pass


@pytest.mark.anyio
async def test_an_address_that_is_none_cannot_be_opened() -> None:
    with pytest.raises(OSError, match="did not contain a transport"):
        async with DbusToolWatchAdapter(address="nonsense").opened({}, context("tool_watch")):
            pass
