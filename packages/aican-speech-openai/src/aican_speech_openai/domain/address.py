from typing import Final

HOSTS: Final = frozenset({"127.0.0.1", "localhost", "::1"})
PORT: Final = 8123


def served_here(host: str | None, port: int | None) -> bool:
    return host in HOSTS and port == PORT


def launches(*, asked: bool | None, here: bool) -> bool:
    return here if asked is None else asked
