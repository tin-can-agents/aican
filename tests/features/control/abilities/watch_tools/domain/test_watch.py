from typing import Final

from aican.features.control.abilities.watch_tools.domain.watch import (
    NOTHING_SEEN,
    Watch,
    appeared,
    left,
    played,
    running,
)
from aican.features.control.domain.running import Running

ONE: Final = "the player"
TWO: Final = "the player 2"
OTHER: Final = "the other"


def seen(name: str = ONE) -> Watch:
    return appeared(NOTHING_SEEN, "Player", name, declared=True)


def playing_since_start() -> Watch:
    return played(seen(), ONE, active=True, fresh=False)


def the_other_starts_playing() -> Watch:
    both = appeared(playing_since_start(), "Other", OTHER, declared=True)
    return played(both, OTHER, active=True, fresh=True)


def player(name: str = ONE, *, active: bool, rank: int | None, main: bool = True) -> Running:
    return Running(alias="Player", name=name, active=active, rank=rank, main=main)


def test_a_tool_that_appears_is_running_and_not_active() -> None:
    assert running(seen()) == (player(active=False, rank=None),)


def test_a_tool_that_leaves_no_longer_runs() -> None:
    assert running(left(seen(), ONE)) == ()


def test_a_tool_that_appears_again_runs_once_and_is_no_longer_active() -> None:
    assert running(appeared(playing_since_start(), "Player", ONE, declared=True)) == (player(active=False, rank=None),)


def test_a_tool_found_playing_at_the_start_has_no_rank() -> None:
    assert running(playing_since_start()) == (player(active=True, rank=None),)


def test_a_tool_that_starts_playing_is_ranked() -> None:
    assert running(played(seen(), ONE, active=True, fresh=True)) == (player(active=True, rank=1),)


def test_a_tool_that_starts_playing_is_ranked_after_the_others() -> None:
    assert running(the_other_starts_playing()) == (
        player(active=True, rank=None),
        Running(alias="Other", name=OTHER, active=True, rank=1, main=True),
    )


def test_the_last_tool_that_starts_playing_is_ranked_last() -> None:
    paused = played(the_other_starts_playing(), ONE, active=False, fresh=True)
    again = played(paused, ONE, active=True, fresh=True)
    assert [each.rank for each in running(again)] == [2, 1]


def test_a_tool_that_goes_on_playing_keeps_its_rank() -> None:
    again = played(the_other_starts_playing(), OTHER, active=True, fresh=True)
    assert running(again) == running(the_other_starts_playing())


def test_a_tool_that_pauses_is_no_longer_active_and_keeps_its_rank() -> None:
    paused = played(the_other_starts_playing(), OTHER, active=False, fresh=True)
    assert running(paused)[1] == Running(alias="Other", name=OTHER, active=False, rank=1, main=True)


def test_a_tool_that_is_not_seen_changes_nothing() -> None:
    assert played(seen(), OTHER, active=True, fresh=True) == seen()


def test_the_declared_name_is_the_one_a_tool_is_reached_by_whatever_its_instances() -> None:
    both = appeared(seen(), "Player", TWO, declared=False)
    assert running(both) == (player(active=False, rank=None), player(TWO, active=False, rank=None, main=False))


def test_the_instances_of_a_tool_whose_declared_name_does_not_run_are_all_reached() -> None:
    both = appeared(appeared(NOTHING_SEEN, "Player", "a", declared=False), "Player", "b", declared=False)
    assert [each.main for each in running(both)] == [True, True]


def test_the_declared_name_of_another_tool_changes_nothing() -> None:
    both = appeared(appeared(NOTHING_SEEN, "Player", "a", declared=False), "Other", OTHER, declared=True)
    assert [each.main for each in running(both)] == [True, True]
