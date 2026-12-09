import logging
from pathlib import Path

from aican_assistant_claude_code.hook_log import log_hook_to


def test_the_folder_of_the_log_file_is_made_when_missing(tmp_path: Path) -> None:
    log_hook_to(tmp_path / "log" / "bridge.log", logging.INFO)
    assert (tmp_path / "log").is_dir()


def test_a_hook_logs_at_the_level_of_the_bridges_log(tmp_path: Path) -> None:
    log_hook_to(tmp_path / "bridge.log", logging.DEBUG)
    assert logging.getLogger().level == logging.DEBUG
