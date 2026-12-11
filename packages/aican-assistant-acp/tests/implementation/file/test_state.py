from pathlib import Path

import pytest
from aican_assistant_acp.implementation.file.state import session_file_of


def test_the_session_file_given_is_the_one_kept() -> None:
    assert session_file_of(Path("/somewhere/session")) == Path("/somewhere/session")


def test_the_session_is_kept_under_the_state_directory_of_the_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", "/state")
    assert session_file_of(None) == Path("/state/aican/acp-session")
