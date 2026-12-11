from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

INHERITED: Final = ("PATH", "HOME")
NEUTRAL: Final = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "NO_COLOR": "1", "TERM": "dumb"}


def neutral(environment: Mapping[str, str]) -> dict[str, str]:
    inherited = {name: environment[name] for name in INHERITED if name in environment}
    return {**inherited, **NEUTRAL}
