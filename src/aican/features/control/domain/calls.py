import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from aican.features.control.domain.action import DesktopLaunch, ProgramLaunch, launch_of
from aican.features.control.domain.values import is_listing, texts_of

PULSE_SINK: Final = "PULSE_SINK"
ABSOLUTE_URI: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:.+", re.DOTALL)
TARGETS: Final = "targets"
SINGLE: Final = frozenset({"file", "uri"})


type Action = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    action: Action
    parameters: Mapping[str, object]
    arguments: Mapping[str, object]
    instance: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    action: DesktopLaunch
    targets: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Start:
    action: ProgramLaunch
    targets: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str


def environment_for(sink: str | None) -> dict[str, str]:
    return {} if sink is None else {PULSE_SINK: sink}


def launches(action: Action) -> bool:
    return launch_of(action) is not None


def target_refusal(target: object) -> str | None:
    if not isinstance(target, str):
        return f"{target!r} is not a path or an address"
    if "\0" in target:
        return f"{target!r} holds a NUL character"
    if target.startswith("/") or ABSOLUTE_URI.fullmatch(target):
        return None
    return f"{target!r} is neither an absolute path nor an absolute URI with its scheme"


def _unexpected(arguments: Mapping[str, object]) -> Refused | None:
    extra = sorted(name for name in arguments if name != TARGETS)
    return Refused(reason=f"not taken: {', '.join(extra)}") if extra else None


def _refused(targets: list[object] | tuple[object, ...]) -> Refused | None:
    refusals = [refusal for refusal in map(target_refusal, targets) if refusal is not None]
    return Refused(reason="; ".join(refusals)) if refusals else None


def _checked(action: DesktopLaunch, targets: list[object] | tuple[object, ...]) -> Launch | Refused:
    if targets and action.targets is None:
        return Refused(reason="this application is launched without files or addresses")
    if len(targets) > 1 and action.targets in SINGLE:
        return Refused(reason="this application takes one file or address at most")
    return _refused(targets) or Launch(action=action, targets=texts_of(targets) or ())


def _given(arguments: Mapping[str, object]) -> list[object] | tuple[object, ...] | Refused:
    unexpected = _unexpected(arguments)
    if unexpected is not None:
        return unexpected
    given = arguments.get(TARGETS, [])
    return given if is_listing(given) else Refused(reason="targets is a list of paths or addresses")


def _launch(action: DesktopLaunch, arguments: Mapping[str, object]) -> Launch | Refused:
    given = _given(arguments)
    return given if isinstance(given, Refused) else _checked(action, given)


def _start(action: ProgramLaunch, arguments: Mapping[str, object]) -> Start | Refused:
    given = _given(arguments)
    if isinstance(given, Refused):
        return given
    return _refused(given) or Start(action=action, targets=texts_of(given) or ())


def launch_call(action: Action, arguments: Mapping[str, object]) -> Launch | Start | Refused | None:
    match launch_of(action):
        case DesktopLaunch() as launch:
            return _launch(launch, arguments)
        case ProgramLaunch() as launch:
            return _start(launch, arguments)
        case _:
            return None
