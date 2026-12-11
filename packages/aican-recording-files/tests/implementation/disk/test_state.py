from pathlib import Path

import pytest
from aican_recording_files.implementation.disk.state import directory_of


def test_the_directory_given_is_the_one_written_to() -> None:
    assert directory_of(Path("/somewhere")) == Path("/somewhere")


def test_the_recordings_are_kept_in_the_state_directory_by_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert directory_of(None) == tmp_path / "aican" / "recordings"
