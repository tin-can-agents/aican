from pathlib import Path

import pytest
from aican_agent_output_socket.implementation.disk.runtime import socket_path


def test_the_socket_given_is_the_one_opened() -> None:
    assert socket_path(Path("/somewhere/said.sock")) == Path("/somewhere/said.sock")


def test_the_socket_is_in_the_runtime_directory_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert socket_path(None) == tmp_path / "aican" / "agent-output.sock"
