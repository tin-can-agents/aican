import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, TypeIs

if TYPE_CHECKING:
    from collections.abc import Mapping

TARGETS: Final = "targets"
ABSOLUTE_URI: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:.+", re.DOTALL)


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str


def target_refusal(target: object) -> str | None:
    if not isinstance(target, str):
        return f"{target!r} is not a path or an address"
    if "\0" in target:
        return f"{target!r} holds a NUL character"
    if target.startswith("/") or ABSOLUTE_URI.fullmatch(target):
        return None
    return f"{target!r} is neither an absolute path nor an absolute URI with its scheme"


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def given_targets(arguments: Mapping[str, object]) -> tuple[str, ...] | Refused:
    extra = sorted(name for name in arguments if name != TARGETS)
    if extra:
        return Refused(reason=f"not taken: {', '.join(extra)}")
    given = arguments.get(TARGETS, [])
    if not _is_list(given):
        return Refused(reason="targets is a list of paths or addresses")
    refusals = [refusal for refusal in map(target_refusal, given) if refusal is not None]
    if refusals:
        return Refused(reason="; ".join(refusals))
    return tuple(target for target in given if isinstance(target, str))
