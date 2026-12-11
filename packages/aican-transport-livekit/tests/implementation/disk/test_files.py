from pathlib import Path

from aican_transport_livekit.implementation.disk.files import kept, write_private


def test_the_file_asked_for_is_the_one_used(tmp_path: Path) -> None:
    assert kept(tmp_path / "phones.json", "other.json") == tmp_path / "phones.json"


def test_a_file_is_kept_with_the_state_of_the_bridge_by_default() -> None:
    assert kept(None, "phones.json").parts[-3:] == ("aican", "livekit", "phones.json")


def test_a_file_written_is_readable_by_its_owner_only(tmp_path: Path) -> None:
    write_private(tmp_path / "file", b"content")
    assert (tmp_path / "file").stat().st_mode & 0o777 == 0o600


def test_a_folder_made_is_open_to_its_owner_only(tmp_path: Path) -> None:
    write_private(tmp_path / "state" / "file", b"content")
    assert (tmp_path / "state").stat().st_mode & 0o777 == 0o700


def test_a_file_written_replaces_the_one_before_and_leaves_no_draft(tmp_path: Path) -> None:
    write_private(tmp_path / "file", b"before")
    write_private(tmp_path / "file", b"after")
    assert [(path.name, path.read_bytes()) for path in tmp_path.iterdir()] == [("file", b"after")]
