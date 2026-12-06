import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, override

import anyio
from aican_kernel.problems import Category, Problem
from aican_local_control.ports import LocalControl, LocalControlAdapter

from aican_local_control_none.settings import SCHEMA

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from aican_kernel.adapter import Context, Schema, Section
    from aican_local_control.ports import Orders
    from anyio.abc import TaskStatus

logger = logging.getLogger(__name__)


class Unreachable(LocalControl):
    @override
    async def serve(self, _orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        logger.info("local control is off: its adapter takes no order")
        task_status.started()


class NoLocalControlAdapter(LocalControlAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return SCHEMA

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        return [
            Problem(category=Category.COULD_NOT_START, message="this local control has no setting", detail=key)
            for key in sorted(section)
        ]

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[LocalControl]:
        yield Unreachable()
