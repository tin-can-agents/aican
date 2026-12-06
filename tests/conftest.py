from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aican_testing.session_bus import running_bus
from anyio.abc import Process


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


@pytest.fixture
async def stoppable_bus(tmp_path: Path) -> AsyncIterator[tuple[str, Process]]:
    async with running_bus(tmp_path) as running:
        yield running


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
