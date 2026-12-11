from typing import TYPE_CHECKING, Final, TypeIs

if TYPE_CHECKING:
    from aican_tool_launch.ports import Action

KIND: Final = "program-launch"


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def program_of(action: Action) -> tuple[str, ...]:
    argv = action.get("argv")
    if action.get("kind") != KIND or not _is_list(argv):
        return ()
    words = tuple(word for word in argv if isinstance(word, str))
    return words if len(words) == len(argv) else ()


def setsid_argv(setsid: str, program: tuple[str, ...], targets: tuple[str, ...]) -> tuple[str, ...]:
    return (setsid, "--fork", *program, *targets)
