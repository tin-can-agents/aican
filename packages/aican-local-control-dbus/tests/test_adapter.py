from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_local_control_dbus.adapter import DbusLocalControlAdapter
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.local_control_conformance import LocalControlConformance
from aican_testing.session_bus import running_bus


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


class TestConforms(LocalControlConformance, AdapterConformance):
    @pytest.fixture
    def local_control_adapter(self, bus: str) -> DbusLocalControlAdapter:
        return DbusLocalControlAdapter(address=bus)

    @pytest.fixture
    def local_control_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, local_control_adapter: DbusLocalControlAdapter) -> DbusLocalControlAdapter:
        return local_control_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, local_control_section: Section) -> Section:
        return local_control_section


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [(each.detail, each.category) for each in DbusLocalControlAdapter().problems({"volume": 1})] == [
        ("volume", Category.COULD_NOT_START)
    ]


def test_it_is_available_everywhere() -> None:
    assert DbusLocalControlAdapter().available()


@pytest.mark.anyio
async def test_a_session_bus_out_of_reach_cannot_be_opened(tmp_path: Path) -> None:
    adapter = DbusLocalControlAdapter(address=f"unix:path={tmp_path / 'none'}")
    with pytest.raises(OSError, match=r"none|No such file"):
        async with adapter.opened({}, context("local_control", {})):
            pass


@pytest.mark.anyio
async def test_an_address_that_is_none_cannot_be_opened() -> None:
    with pytest.raises(OSError, match="did not contain a transport"):
        async with DbusLocalControlAdapter(address="nonsense").opened({}, context("local_control", {})):
            pass
