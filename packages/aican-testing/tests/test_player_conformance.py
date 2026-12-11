from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

import anyio
import anyio.lowlevel
import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_player.ports import Output, Player, Players
from aican_player.track import Ended, Fades, Track
from aican_testing.player_conformance import (
    HIDDEN,
    NOWHERE,
    Deaf,
    PlayerConformance,
    heard_from_nowhere,
    no_fade,
    unfilled,
)

pytestmark = pytest.mark.anyio

SILENT = Ended(heard=False, reason="no such file")


async def _never() -> Ended:
    await anyio.sleep(60)
    return SILENT


class ScriptedPlayer:
    def __init__(self, ended: Ended | None) -> None:
        self._ended: Ended | None = ended

    async def play(self, _track: Track, /, *, rising: bool, resumed: bool) -> Ended:
        del rising, resumed
        await anyio.lowlevel.checkpoint()
        return await _never() if self._ended is None else self._ended

    async def pause(self) -> None:
        await anyio.lowlevel.checkpoint()

    async def resume(self) -> None:
        await anyio.lowlevel.checkpoint()


class ScriptedPlayers:
    def player(self, output: Output, fades: Callable[[], Fades], /) -> Player:
        del output, fades
        return ScriptedPlayer(SILENT)


class ScriptedAdapter:
    @property
    def schema(self) -> Schema:
        return {}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Players]:
        yield ScriptedPlayers()


class TestAPlayerConforms(PlayerConformance):
    @pytest.fixture
    def player_adapter(self) -> ScriptedAdapter:
        return ScriptedAdapter()

    @pytest.fixture
    def player_section(self) -> Section:
        return {}


def test_an_object_without_the_methods_of_the_port_does_not_fill_it() -> None:
    assert unfilled(object()) == ["the adapter does not fill the port"]


async def test_a_track_that_is_nowhere_and_is_heard_is_wrong() -> None:
    assert await heard_from_nowhere(ScriptedPlayer(Ended(heard=True, reason="done"))) == [
        "a track that is nowhere was heard"
    ]


async def test_a_track_that_ends_without_a_reason_is_wrong() -> None:
    assert await heard_from_nowhere(ScriptedPlayer(Ended(heard=False, reason=None))) == [
        "a track that is nowhere ended without a reason"
    ]


async def test_a_reason_that_holds_the_location_of_the_track_is_wrong() -> None:
    assert await heard_from_nowhere(ScriptedPlayer(Ended(heard=False, reason=f"{HIDDEN} is missing"))) == [
        "the reason holds the location of the track"
    ]


async def test_a_track_that_never_ends_is_wrong() -> None:
    assert await heard_from_nowhere(ScriptedPlayer(None), patience=0.01) == ["a track that is nowhere never ended"]


def test_the_output_given_hears_nothing_and_changes_nothing() -> None:
    deaf = Deaf()
    deaf.play(b"\x01\x00")
    deaf.stop()
    assert (deaf.played, deaf.queued(), list(deaf.treated(iter([b"\x01"])))) == (0, 0, [b"\x01"])


def test_the_location_of_the_track_that_is_nowhere_is_not_shown() -> None:
    assert (HIDDEN in NOWHERE.location, HIDDEN in NOWHERE.shown, no_fade().rise) == (True, False, 0.0)
