from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.running import Running


def playing() -> ToolWatch:
    watch = ToolWatch()
    watch.appeared("Player", "the player", declared=True)
    watch.played("the player", active=True, fresh=False)
    return watch


def test_nothing_runs_before_anything_is_seen() -> None:
    assert ToolWatch().running() == ()


def test_a_tool_seen_playing_is_active() -> None:
    assert playing().running() == (Running(alias="Player", name="the player", active=True, rank=None, main=True),)


def test_a_tool_that_leaves_no_longer_runs() -> None:
    watch = playing()
    watch.left("the player")
    assert watch.running() == ()
