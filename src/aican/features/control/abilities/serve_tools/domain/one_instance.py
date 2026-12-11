from dataclasses import dataclass, replace
from enum import Enum
from typing import assert_never

from aican.features.control.domain.ports import Done, Failed, Outcome


@dataclass(frozen=True, slots=True, kw_only=True)
class Presence:
    name: str
    running: bool
    strays: tuple[str, ...]


class Step(Enum):
    LAUNCH = "launch"
    LEAVE = "leave it running"
    OPEN = "open in it"


def next_step(presence: Presence, targets: tuple[str, ...]) -> Step:
    if not presence.running:
        return Step.LAUNCH
    return Step.OPEN if targets else Step.LEAVE


def _running(alias: str, presence: Presence) -> str:
    return f"{alias} already runs under {presence.name}"


def left(alias: str, presence: Presence) -> Done:
    return Done(value=f"{_running(alias, presence)}: nothing started")


def opened(alias: str, presence: Presence, targets: tuple[str, ...]) -> Done:
    return Done(value=f"{_running(alias, presence)}: opened {', '.join(targets)} in it, nothing started")


def unopened(alias: str, presence: Presence, targets: tuple[str, ...]) -> Failed:
    listed = ", ".join(targets)
    reason = f"{_running(alias, presence)} and none of its accepted commands opens {listed}: nothing started"
    return Failed(reason=reason)


def told(outcome: Outcome, strays: tuple[str, ...]) -> Outcome:
    if not strays:
        return outcome
    note = f"also running under {', '.join(strays)}, which the bridge does not drive"
    match outcome:
        case Failed(reason=reason):
            return replace(outcome, reason=f"{reason}; {note}")
        case Done(value=None):
            return Done(value=f"done; {note}")
        case Done(value=value):
            return Done(value=f"{value}; {note}")
        case _:
            assert_never(outcome)
