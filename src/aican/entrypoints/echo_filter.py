import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_echo_filter.discovery import echo_filter_adapter
from aican_echo_filter.settings import FEWEST_WORDS, LIKENESS, WINDOW

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import published
from aican.features.hearing.domain.noise import normalized

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

    from aican_echo_filter.ports import EchoFilter
    from aican_kernel.adapter import Publish

    from aican.configuration.settings import EchoFilterSettings
    from aican.entrypoints.lifecycle import Switched

logger = logging.getLogger(__name__)

ECHO_FILTER: Final = "echo_filter"


def opened_echo_filter(settings: EchoFilterSettings, publish: Publish) -> AbstractAsyncContextManager[EchoFilter]:
    adapter = adapter_of(echo_filter_adapter, settings, "echo filter")
    section = {
        **section_of(settings),
        WINDOW: settings.window,
        FEWEST_WORDS: settings.fewest_words,
        LIKENESS: settings.likeness,
    }
    return published(ECHO_FILTER, adapter.opened(section, context_of(ECHO_FILTER, publish)), publish)


@dataclass(frozen=True, slots=True, kw_only=True)
class Filtering:
    switch: Switched[EchoFilter]

    def said(self, sentence: str, at: float, /) -> None:
        self.switch.current.said(normalized(sentence), at)

    def __call__(self, text: str, /) -> bool:
        return self.switch.current.echoes(normalized(text))

    async def reload(self, running: EchoFilterSettings, loaded: EchoFilterSettings, publish: Publish) -> bool:
        if running == loaded:
            return True
        try:
            await self.switch.switch(opened_echo_filter(loaded, publish))
        except (LookupError, OSError, RuntimeError, ValueError) as error:
            logger.warning("the echo filter is kept, the new one could not start: %s", error)
            return False
        logger.info("echo filter rebuilt: %s", loaded.adapter)
        return True
