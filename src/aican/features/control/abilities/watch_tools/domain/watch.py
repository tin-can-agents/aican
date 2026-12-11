from dataclasses import dataclass, replace
from typing import Final

from aican.features.control.domain.running import Running


@dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    alias: str
    name: str
    declared: bool
    active: bool
    rank: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Watch:
    seen: tuple[Seen, ...]
    ranks: int


NOTHING_SEEN: Final = Watch(seen=(), ranks=0)


def left(watch: Watch, name: str) -> Watch:
    return replace(watch, seen=tuple(seen for seen in watch.seen if seen.name != name))


def appeared(watch: Watch, alias: str, name: str, *, declared: bool) -> Watch:
    others = left(watch, name)
    seen = Seen(alias=alias, name=name, declared=declared, active=False, rank=None)
    return replace(others, seen=(*others.seen, seen))


def _played(watch: Watch, seen: Seen, *, active: bool, fresh: bool) -> Watch:
    rises = fresh and active and not seen.active
    ranks = watch.ranks + 1 if rises else watch.ranks
    now = replace(seen, active=active, rank=ranks if rises else seen.rank)
    return Watch(seen=tuple(now if each is seen else each for each in watch.seen), ranks=ranks)


def played(watch: Watch, name: str, *, active: bool, fresh: bool) -> Watch:
    seen = next((each for each in watch.seen if each.name == name), None)
    return watch if seen is None else _played(watch, seen, active=active, fresh=fresh)


def _main(watch: Watch, seen: Seen) -> bool:
    return seen.declared or not any(each.declared for each in watch.seen if each.alias == seen.alias)


def running(watch: Watch) -> tuple[Running, ...]:
    return tuple(
        Running(alias=seen.alias, name=seen.name, active=seen.active, rank=seen.rank, main=_main(watch, seen))
        for seen in watch.seen
    )
