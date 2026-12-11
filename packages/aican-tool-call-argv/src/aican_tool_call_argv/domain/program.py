from typing import TYPE_CHECKING, Final, TypeIs

from aican_tool_call.ports import Done, Failed

if TYPE_CHECKING:
    from aican_tool_call.ports import Action, Call, Outcome

KIND: Final = "argv"
LONGEST_REASON: Final = 200


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def argv_of(action: Action) -> tuple[str, ...] | None:
    argv = action.get("argv")
    if action.get("kind") != KIND or not _is_list(argv):
        return None
    words = tuple(word for word in argv if isinstance(word, str) and "\0" not in word)
    return words if len(words) == len(argv) and words and words[0].startswith("/") else None


def program_of(call: Call) -> tuple[str, ...] | Failed:
    argv = argv_of(call.action)
    if argv is None:
        return Failed(reason="this command is not a program to run")
    if call.arguments:
        return Failed(reason=f"not taken: {', '.join(sorted(call.arguments))}")
    return argv


def _last_line(written: str) -> str:
    lines = [line.strip() for line in written.splitlines() if line.strip()]
    return f": {lines[-1][:LONGEST_REASON]}" if lines else ""


def outcome_of(program: str, code: int, written: str) -> Outcome:
    if code == 0:
        return Done(value=None)
    return Failed(reason=f"{program} ended with code {code}{_last_line(written)}")
