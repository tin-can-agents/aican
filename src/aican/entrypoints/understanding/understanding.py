from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_encoder.discovery import encoder_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import published

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence
    from contextlib import AbstractAsyncContextManager

    from aican_encoder.ports import Encoder, Scores
    from aican_kernel.adapter import Publish

    from aican.configuration.settings import UnderstandingSettings
    from aican.entrypoints.lifecycle import Switched

UNDERSTANDING: Final = "understanding"


@asynccontextmanager
async def _scoring(
    opening: AbstractAsyncContextManager[Encoder], examples: Sequence[Sequence[str]]
) -> AsyncGenerator[Scores]:
    async with opening as encoder:
        yield await anyio.to_thread.run_sync(encoder.scorer, examples)


def opened_scores(
    settings: UnderstandingSettings, examples: Sequence[Sequence[str]], publish: Publish
) -> AbstractAsyncContextManager[Scores]:
    adapter = adapter_of(encoder_adapter, settings, "encoder")
    opening = adapter.opened(section_of(settings), context_of(UNDERSTANDING, publish, partial(section_of, settings)))
    return published(UNDERSTANDING, _scoring(opening, examples), publish)


@dataclass(frozen=True, slots=True, kw_only=True)
class Scoring:
    switch: Switched[Scores]

    def __call__(self, text: str, /) -> Sequence[float]:
        return self.switch.current(text)
