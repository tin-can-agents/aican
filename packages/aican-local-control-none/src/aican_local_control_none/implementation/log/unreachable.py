import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import anyio
from aican_local_control.ports import LocalControl

if TYPE_CHECKING:
    from aican_local_control.ports import Orders
    from anyio.abc import TaskStatus

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Unreachable(LocalControl):
    @override
    async def serve(self, _orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        logger.info("local control is off: its adapter takes no order")
        task_status.started()
