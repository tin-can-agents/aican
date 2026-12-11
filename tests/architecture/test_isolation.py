import os
from pathlib import Path


def test_the_tests_reach_no_service_of_the_session() -> None:
    assert not (Path(os.environ["XDG_RUNTIME_DIR"]) / "systemd").exists()


def test_the_tests_reach_no_session_bus() -> None:
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path={os.environ['XDG_RUNTIME_DIR']}/bus"
