from pathlib import Path

from aican_assistant_claude_code.hook_log import log_hook_to


def test_the_folder_of_the_log_file_is_made_when_missing(tmp_path: Path) -> None:
    log_hook_to(tmp_path / "log" / "bridge.log")
    assert (tmp_path / "log").is_dir()
