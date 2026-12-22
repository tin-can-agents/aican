from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aican_kernel.adapter import Section
from aican_player_mpris.adapter import MprisPlayerAdapter
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.player_conformance import PlayerConformance
from aican_testing.session_bus import running_bus

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


class TestMprisPlayerConforms(PlayerConformance, AdapterConformance):
    @pytest.fixture
    def player_adapter(self, bus: str) -> MprisPlayerAdapter:
        return MprisPlayerAdapter(address=bus)

    @pytest.fixture
    def player_section(self) -> Section:
        return {"name": "nobody", "patience": 1}

    @pytest.fixture
    def adapter(self, player_adapter: MprisPlayerAdapter) -> MprisPlayerAdapter:
        return player_adapter

    @pytest.fixture
    def section(self, player_section: Section) -> Section:
        return player_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def test_the_name_of_the_player_is_required() -> None:
    assert [problem.detail for problem in MprisPlayerAdapter().problems({})] == ["name"]


def test_it_is_available_everywhere() -> None:
    assert MprisPlayerAdapter().available()


async def test_a_session_bus_out_of_reach_cannot_be_opened(tmp_path: Path) -> None:
    adapter = MprisPlayerAdapter(address=f"unix:path={tmp_path / 'none'}")
    with pytest.raises(OSError, match=r"none|No such file"):
        async with adapter.opened({"name": "vlc"}, context("player", {"name": "vlc"})):
            pass


async def test_an_address_that_is_none_cannot_be_opened() -> None:
    with pytest.raises(OSError, match="did not contain a transport"):
        async with MprisPlayerAdapter(address="nonsense").opened({"name": "vlc"}, context("player", {"name": "vlc"})):
            pass
