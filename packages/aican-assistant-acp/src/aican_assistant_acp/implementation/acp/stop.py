from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class Stop:
    def __init__(self) -> None:
        self.stopped: bool = False
        self.listeners: list[Callable[[], None]] = []

    def hoist(self) -> None:
        self.stopped = True
        for listener in self.listeners:
            listener()

    def lower(self) -> bool:
        was = self.stopped
        self.stopped = False
        return was
