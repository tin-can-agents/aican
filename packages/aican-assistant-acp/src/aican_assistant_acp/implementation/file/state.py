from typing import TYPE_CHECKING

from platformdirs import user_state_path

if TYPE_CHECKING:
    from pathlib import Path


def session_file_of(given: Path | None) -> Path:
    return given or user_state_path("aican") / "acp-session"
