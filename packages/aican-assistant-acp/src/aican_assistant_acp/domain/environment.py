from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


def environment_of(
    passed: tuple[str, ...], inherited: Mapping[str, str], explicit: Mapping[str, str]
) -> dict[str, str]:
    return {**{name: inherited[name] for name in passed if name in inherited}, **explicit}
