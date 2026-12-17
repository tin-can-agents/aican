from typing import Final

import anyio
import pytest
from aican_local_control.ports import Unreached
from aican_local_control_none.implementation.log.unreachable import Unreachable
from aican_testing.local_control_conformance import Unasked

NO_BRIDGE: Final = Unreached(reason="the local control of the settings is none: no bridge takes an order from here")


@pytest.mark.anyio
async def test_it_says_that_no_order_is_taken(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with anyio.create_task_group() as tasks:
        await tasks.start(Unreachable().serve, Unasked())
    assert "local control is off: its adapter takes no order" in caplog.text


@pytest.mark.anyio
async def test_a_pause_of_the_listening_says_that_no_bridge_takes_orders() -> None:
    assert await Unreachable().pause_listening() == NO_BRIDGE


@pytest.mark.anyio
async def test_a_resume_of_the_listening_says_that_no_bridge_takes_orders() -> None:
    assert await Unreachable().resume_listening() == NO_BRIDGE


@pytest.mark.anyio
async def test_a_choice_of_the_transport_says_that_no_bridge_takes_orders() -> None:
    assert await Unreachable().choose_transport("pipewire") == NO_BRIDGE
