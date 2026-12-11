from typing import TYPE_CHECKING

from platformdirs import user_runtime_path

if TYPE_CHECKING:
    from pathlib import Path


def socket_path(given: Path | None) -> Path:
    return given or user_runtime_path("aican") / "agent-output.sock"
