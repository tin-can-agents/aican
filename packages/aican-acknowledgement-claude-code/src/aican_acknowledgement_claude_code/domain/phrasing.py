from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Set as AbstractSet


def skipped(*, closed: bool, route: str | None, routed: AbstractSet[str]) -> str | None:
    if closed:
        return "closed"
    if route in routed:
        return "kept by the router"
    return None
