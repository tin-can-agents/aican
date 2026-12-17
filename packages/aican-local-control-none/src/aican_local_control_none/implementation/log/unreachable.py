import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

import anyio
from aican_local_control.ports import LocalControl, Unreached

if TYPE_CHECKING:
    from aican_local_control.choices import TransportChoice
    from aican_local_control.ports import Orders
    from anyio.abc import TaskStatus

UNREACHED: Final = Unreached(reason="the local control of the settings is none: no bridge takes an order from here")

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Unreachable(LocalControl):
    @override
    async def serve(self, _orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        logger.info("local control is off: its adapter takes no order")
        task_status.started()

    @override
    async def pause_listening(self) -> Unreached | None:
        return UNREACHED

    @override
    async def resume_listening(self) -> Unreached | None:
        return UNREACHED

    @override
    async def choose_transport(self, _name: str, /) -> TransportChoice | Unreached:
        return UNREACHED
