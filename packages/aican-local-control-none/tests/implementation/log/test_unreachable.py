import anyio
import pytest
from aican_local_control_none.implementation.log.unreachable import Unreachable
from aican_testing.local_control_conformance import Unasked


@pytest.mark.anyio
async def test_it_says_that_no_order_is_taken(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with anyio.create_task_group() as tasks:
        await tasks.start(Unreachable().serve, Unasked())
    assert "local control is off: its adapter takes no order" in caplog.text
