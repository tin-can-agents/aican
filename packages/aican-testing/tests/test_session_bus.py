from pathlib import Path

import pytest
from aican_testing.session_bus import running_bus

pytestmark = pytest.mark.anyio


async def test_a_private_session_bus_is_given_by_its_address(tmp_path: Path) -> None:
    async with running_bus(tmp_path) as (address, _):
        assert address.startswith("unix:abstract=aican-test-")


async def test_a_bus_stopped_by_its_user_is_not_stopped_again(tmp_path: Path) -> None:
    async with running_bus(tmp_path) as (_, daemon):
        daemon.terminate()
        _ = await daemon.wait()
    assert daemon.returncode is not None
