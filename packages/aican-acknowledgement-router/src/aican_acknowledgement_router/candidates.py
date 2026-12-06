from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping


def candidates(pools: Mapping[str, Collection[str]], kind: str, last: str | None) -> tuple[str, ...]:
    pool = tuple(pools.get(kind, ()))
    others = tuple(sentence for sentence in pool if sentence != last)
    return others or pool
