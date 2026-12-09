import logging
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def root_level_kept() -> Iterator[None]:
    level = logging.getLogger().level
    yield
    logging.getLogger().setLevel(level)
