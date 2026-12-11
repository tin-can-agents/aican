from pathlib import Path

from aican_assistant_acp.implementation.file.saved_session import SavedSession


def test_nothing_is_saved_before_a_first_session(tmp_path: Path) -> None:
    assert SavedSession(tmp_path / "session").read() is None


def test_a_session_saved_is_read_back(tmp_path: Path) -> None:
    saved = SavedSession(tmp_path / "state" / "aican" / "session")
    saved.write("s1")
    assert saved.read() == "s1"


def test_an_empty_file_holds_no_session(tmp_path: Path) -> None:
    _ = (tmp_path / "session").write_text("\n", encoding="utf-8")
    assert SavedSession(tmp_path / "session").read() is None


def test_the_folder_made_for_the_session_is_private(tmp_path: Path) -> None:
    SavedSession(tmp_path / "state" / "session").write("s1")
    assert (tmp_path / "state").stat().st_mode & 0o777 == 0o700


def test_a_session_forgotten_is_not_read_back(tmp_path: Path) -> None:
    saved = SavedSession(tmp_path / "session")
    saved.write("s1")
    saved.forget()
    assert saved.read() is None


def test_forgetting_a_session_never_saved_changes_nothing(tmp_path: Path) -> None:
    SavedSession(tmp_path / "session").forget()
    assert not (tmp_path / "session").exists()
