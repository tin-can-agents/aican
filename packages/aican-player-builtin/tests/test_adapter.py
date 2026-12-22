import pytest
from aican_kernel.adapter import Section
from aican_player_builtin.adapter import BuiltinPlayerAdapter
from aican_player_builtin.implementation.ffmpeg.player import FfmpegPlayers
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.player_conformance import PlayerConformance

pytestmark = pytest.mark.anyio


class TestBuiltinPlayerConforms(PlayerConformance, AdapterConformance):
    @pytest.fixture
    def player_adapter(self) -> BuiltinPlayerAdapter:
        return BuiltinPlayerAdapter()

    @pytest.fixture
    def player_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, player_adapter: BuiltinPlayerAdapter) -> BuiltinPlayerAdapter:
        return player_adapter

    @pytest.fixture
    def section(self, player_section: Section) -> Section:
        return player_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_opens_the_players_of_ffmpeg() -> None:
    async with BuiltinPlayerAdapter().opened({}, context("player", {})) as players:
        assert isinstance(players, FfmpegPlayers)


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in BuiltinPlayerAdapter().problems({"volume": 1})] == ["volume"]


def test_it_is_available_everywhere() -> None:
    assert BuiltinPlayerAdapter().available()
