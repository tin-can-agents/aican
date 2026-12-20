from typing import TYPE_CHECKING, ClassVar, Final

import anyio
import pytest
from aican_player.ports import PlayerAdapter
from aican_player.track import Ended, Fades, Track

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import Iterator

    from aican_kernel.adapter import Section
    from aican_player.ports import Player, Players

BRICK: Final = "player"
PATIENCE: Final = 30.0
HIDDEN: Final = "hidden-in-the-address"
NOWHERE: Final = Track(
    location=f"/no/such/place/{HIDDEN}.wav", shown="a track that is nowhere", live=False, timeout=None
)


class Deaf:
    def __init__(self) -> None:
        self.played: int = 0

    def play(self, pcm: bytes, /) -> None:
        self.played += len(pcm)

    def stop(self) -> None:
        self.played = 0

    def queued(self) -> int:
        return 0

    def treated[U](self, frames: Iterator[bytes | U], /) -> Iterator[bytes | U]:
        return frames


def no_fade() -> Fades:
    return Fades(rise=0.0, fall=0.0)


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, PlayerAdapter) else ["the adapter does not fill the port"]


def connected(players: Players) -> Player:
    return players.player(Deaf(), no_fade)


async def heard_from_nowhere(player: Player, patience: float = PATIENCE) -> list[str]:
    with anyio.move_on_after(patience):
        return _ended(await player.play(NOWHERE, rising=False, resumed=False))
    return ["a track that is nowhere never ended"]


def _ended(ended: Ended) -> list[str]:
    heard = ["a track that is nowhere was heard"] if ended.heard else []
    told = [] if ended.reason else ["a track that is nowhere ended without a reason"]
    leaked = ["the reason holds the location of the track"] if HIDDEN in (ended.reason or "") else []
    return heard + told + leaked


class PlayerConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, player_adapter: PlayerAdapter) -> None:
        nothing_wrong(unfilled(player_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(self, player_adapter: PlayerAdapter) -> None:
        nothing_wrong(undescribed(player_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, player_adapter: PlayerAdapter, player_section: Section
    ) -> None:
        nothing_wrong(problems(player_adapter, player_section))

    async def test_a_track_that_is_nowhere_is_not_heard_and_says_why_without_its_location(
        self, player_adapter: PlayerAdapter, player_section: Section
    ) -> None:
        async with player_adapter.opened(player_section, context(BRICK, player_section)) as players:
            nothing_wrong(await heard_from_nowhere(connected(players)))

    async def test_pausing_and_resuming_while_nothing_plays_do_nothing(
        self, player_adapter: PlayerAdapter, player_section: Section
    ) -> None:
        async with player_adapter.opened(player_section, context(BRICK, player_section)) as players:
            player = connected(players)
            await player.pause()
            await player.resume()
            nothing_wrong(await heard_from_nowhere(player))

    async def test_a_track_can_be_cut_short(self, player_adapter: PlayerAdapter, player_section: Section) -> None:
        async with player_adapter.opened(player_section, context(BRICK, player_section)) as players:
            player = connected(players)
            with anyio.move_on_after(0):
                _ = await player.play(NOWHERE, rising=True, resumed=True)
            nothing_wrong(await heard_from_nowhere(player))
