import os
from importlib.metadata import entry_points

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_collection() -> None:
    for launch in entry_points(group="aican.launches"):
        os.environ.update(launch.load().variables(os.environ))
