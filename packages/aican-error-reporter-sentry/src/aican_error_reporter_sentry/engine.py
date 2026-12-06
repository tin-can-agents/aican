import logging
from typing import TYPE_CHECKING

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

if TYPE_CHECKING:
    from sentry_sdk.transport import Transport


def started(transport: Transport | None = None) -> None:
    _ = sentry_sdk.init(
        max_breadcrumbs=0,
        data_collection={"stack_frame_variables": False},
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
        transport=transport,
    )
