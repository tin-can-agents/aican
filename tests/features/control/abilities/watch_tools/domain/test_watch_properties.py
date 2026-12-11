from functools import reduce
from typing import Literal

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.watch_tools.domain.watch import (
    NOTHING_SEEN,
    Watch,
    appeared,
    left,
    played,
    running,
)

NAMES = st.sampled_from(["one", "one.instance7", "two"])

type Change = tuple[Literal["appears", "leaves", "plays"], str, bool, bool]

CHANGES = st.lists(st.tuples(st.sampled_from(["appears", "leaves", "plays"]), NAMES, st.booleans(), st.booleans()))


def changed(watch: Watch, change: Change) -> Watch:
    kind, name, first, second = change
    if kind == "appears":
        return appeared(watch, name.partition(".")[0], name, declared="." not in name)
    if kind == "leaves":
        return left(watch, name)
    return played(watch, name, active=first, fresh=second)


def after(changes: list[Change]) -> Watch:
    return reduce(changed, changes, NOTHING_SEEN)


def ranks(watch: Watch) -> list[int]:
    return [each.rank for each in running(watch) if each.rank is not None]


@given(CHANGES)
def test_no_two_running_tools_share_a_rank(changes: list[Change]) -> None:
    assert len(set(ranks(after(changes)))) == len(ranks(after(changes)))


@given(CHANGES, NAMES)
def test_a_name_that_leaves_no_longer_runs(changes: list[Change], name: str) -> None:
    assert name not in {each.name for each in running(left(after(changes), name))}


@given(CHANGES)
def test_a_name_runs_once_at_most(changes: list[Change]) -> None:
    names = [each.name for each in running(after(changes))]
    assert len(set(names)) == len(names)


@given(CHANGES)
def test_every_tool_that_runs_is_reached_by_one_name_at_least(changes: list[Change]) -> None:
    seen = running(after(changes))
    assert {each.alias for each in seen} == {each.alias for each in seen if each.main}
