import re
from dataclasses import dataclass
from typing import Final

SHELL_OPERATORS: Final = frozenset(";&|$`<>()\n\r")
EXECUTE: Final = "execute"
ALLOWING: Final = ("allow_once", "allow_always")
REJECTING: Final = ("reject_once", "reject_always")
TOOL: Final = "{tool}"
SECONDS: Final = "{seconds}"
TOOL_NAME: Final = re.compile(r"[\w-]+")


@dataclass(frozen=True, slots=True, kw_only=True)
class Option:
    option_id: str
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    title: str
    kind: str | None
    command: str | None
    options: tuple[Option, ...]
    main: bool
    background: bool
    timeout: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Accepted:
    prefixes: tuple[str, ...]
    commands: frozenset[str]
    own: str
    after_a_stop: frozenset[str]
    speaking: frozenset[str]
    foreground_limit: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Selected:
    option_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Cancelled:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    outcome: Selected | Cancelled
    refused: str | None
    blocking: bool


def _tool_name(rest: str) -> bool:
    return TOOL_NAME.fullmatch(rest) is not None


def _served(title: str, prefixes: tuple[str, ...]) -> bool:
    return any(title.startswith(prefix) and _tool_name(title.removeprefix(prefix)) for prefix in prefixes)


def _words(command: str) -> list[str]:
    return command.split()


def accepted_command(command: str, commands: frozenset[str]) -> bool:
    words = _words(command)
    return bool(words) and words[0] in commands and not SHELL_OPERATORS & set(command)


def granted(request: Request, accepted: Accepted) -> bool:
    if request.kind == EXECUTE:
        return request.command is not None and accepted_command(request.command, accepted.commands)
    return _served(request.title, accepted.prefixes)


def _own_tool(title: str, kind: str | None, accepted: Accepted) -> str | None:
    rest = title.removeprefix(accepted.own)
    own = kind != EXECUTE and title.startswith(accepted.own) and _tool_name(rest)
    return rest if own else None


def speaks(title: str, kind: str | None, accepted: Accepted) -> bool:
    return _own_tool(title, kind, accepted) in accepted.speaking


def _own_permitted(own: str, accepted: Accepted, *, stopped: bool, unannounced: bool) -> bool:
    return (not stopped or own in accepted.after_a_stop) and (not unannounced or own in accepted.speaking)


def permitted(request: Request, accepted: Accepted, *, stopped: bool, unannounced: bool) -> bool:
    own = _own_tool(request.title, request.kind, accepted)
    if own is not None:
        return _own_permitted(own, accepted, stopped=stopped, unannounced=unannounced)
    if unannounced:
        return False
    if stopped:
        return request.kind != EXECUTE and _served(request.title, accepted.prefixes)
    return granted(request, accepted)


def refused_name(request: Request) -> str:
    words = [] if request.command is None else _words(request.command)
    return words[0] if request.kind == EXECUTE and words else request.title


def _option(options: tuple[Option, ...], kinds: tuple[str, ...]) -> Selected | Cancelled:
    chosen = [option for kind in kinds for option in options if option.kind == kind]
    return Selected(option_id=chosen[0].option_id) if chosen else Cancelled()


def _beyond(timeout: float | None, limit: float) -> bool:
    return timeout is None or timeout > limit


def blocks(request: Request, limit: float) -> bool:
    foreground = request.kind == EXECUTE and request.main and not request.background
    return foreground and limit > 0 and _beyond(request.timeout, limit)


def _rejected(request: Request, refused: str | None, *, blocking: bool) -> Answer:
    return Answer(outcome=_option(request.options, REJECTING), refused=refused, blocking=blocking)


def answer(request: Request, accepted: Accepted, *, stopped: bool, unannounced: bool) -> Answer:
    silent = stopped or unannounced
    if not permitted(request, accepted, stopped=stopped, unannounced=unannounced):
        return _rejected(request, None if silent else refused_name(request), blocking=False)
    if blocks(request, accepted.foreground_limit):
        return _rejected(request, None, blocking=True)
    allowed = _option(request.options, ALLOWING)
    if isinstance(allowed, Selected):
        return Answer(outcome=allowed, refused=None, blocking=False)
    return _rejected(request, None if silent else refused_name(request), blocking=False)


def refusal(sentence: str, tool: str) -> str:
    return sentence.replace(TOOL, tool)


def foreground_notice(sentence: str, limit: float) -> str:
    return sentence.replace(SECONDS, f"{limit:g}")
