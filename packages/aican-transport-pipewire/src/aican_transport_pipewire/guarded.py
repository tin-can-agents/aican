import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class Guarded:
    def __init__(self, process: Callable[[int], None], told: Callable[[str], object]) -> None:
        self._process: Callable[[int], None] = process
        self._told: Callable[[str], object] = told
        self._failed: bool = False

    def __call__(self, frames: int) -> None:
        if self._failed:
            return
        try:
            self._process(frames)
        except Exception as error:
            self._failed = True
            logger.exception("the audio callback failed and no longer runs")
            _ = self._told(f"the audio callback failed: {type(error).__name__}: {error}")
