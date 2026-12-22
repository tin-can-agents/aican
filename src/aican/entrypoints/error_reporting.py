import logging
from contextlib import AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING

from aican_error_reporter.discovery import error_reporter_adapter, error_reporter_names
from aican_error_reporter.settings import BRICK
from aican_kernel.discovery import Unfit, Unknown

from aican.entrypoints.adapters import context_of
from aican.entrypoints.lifecycle import published

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Iterable

    from aican_error_reporter.ports import ErrorReporterAdapter
    from aican_kernel.adapter import Publish

logger = logging.getLogger(__name__)


@asynccontextmanager
async def reporting_errors(
    publish: Publish,
    names: Callable[[], Iterable[str]] = error_reporter_names,
    find: Callable[[str], ErrorReporterAdapter | Unknown | Unfit] = error_reporter_adapter,
) -> AsyncGenerator[None]:
    async with AsyncExitStack() as reporters:
        for name in names():
            match find(name):
                case Unknown() | Unfit():
                    logger.warning("the error reporter %s is not an adapter: no error goes there", name)
                case adapter:
                    opening = adapter.opened({}, context_of(BRICK, publish, dict))
                    reporter = await reporters.enter_async_context(published(BRICK, opening, publish))
                    if reporter.destination is not None:
                        logger.info("errors reported to %s", reporter.destination)
        yield
