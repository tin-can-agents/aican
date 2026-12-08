from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import anyio
import pytest
from aican_kernel.bus import Bus

from aican.configuration.settings import EchoFilterSettings
from aican.entrypoints.echo_filter import Filtering, opened_echo_filter
from aican.entrypoints.lifecycle import Draining, switched

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

pytestmark = pytest.mark.anyio

NONE = EchoFilterSettings(adapter="none")
RAPIDFUZZ = EchoFilterSettings()
PUBLISH = Bus(buffer=1).publish

DRAINING = Draining(port="echo_filter", after=60.0)


@asynccontextmanager
async def filtering(settings: EchoFilterSettings) -> AsyncGenerator[Filtering]:
    async with switched(opened_echo_filter(settings, PUBLISH), DRAINING) as switch:
        yield Filtering(switch=switch)


async def test_a_sentence_heard_back_in_other_case_and_punctuation_is_an_echo() -> None:
    async with filtering(RAPIDFUZZ) as chosen:
        chosen.said("Let me look at your notes.", anyio.current_time())
        assert chosen("LET me look, at your notes!")


async def test_a_section_that_did_not_change_keeps_the_filter() -> None:
    async with filtering(RAPIDFUZZ) as chosen:
        running = chosen.switch.current
        assert await chosen.reload(RAPIDFUZZ, EchoFilterSettings(), PUBLISH)
        assert chosen.switch.current is running


async def test_a_changed_section_rebuilds_the_filter() -> None:
    async with filtering(NONE) as chosen:
        assert await chosen.reload(NONE, RAPIDFUZZ, PUBLISH)
        chosen.said("Go on.", anyio.current_time())
        assert chosen("Go on.")


async def test_a_filter_that_cannot_start_leaves_the_running_one(caplog: pytest.LogCaptureFixture) -> None:
    async with filtering(RAPIDFUZZ) as chosen:
        running = chosen.switch.current
        assert not await chosen.reload(RAPIDFUZZ, EchoFilterSettings(adapter="no-such-filter"), PUBLISH)
        assert chosen.switch.current is running
    assert "the echo filter is kept" in caplog.text
