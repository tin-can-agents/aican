import os
from importlib.metadata import entry_points
from tempfile import TemporaryDirectory

import pytest


def pytest_configure(config: pytest.Config) -> None:
    runtime = TemporaryDirectory(prefix="aican-tests-")
    config.add_cleanup(runtime.cleanup)
    os.environ["XDG_RUNTIME_DIR"] = runtime.name
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime.name}/bus"


@pytest.hookimpl(tryfirst=True)
def pytest_collection() -> None:
    for launch in entry_points(group="aican.launches"):
        os.environ.update(launch.load().variables(os.environ))
