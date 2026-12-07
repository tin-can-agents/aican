import logging
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from pathlib import Path

LOG_FORMAT: Final = "%(asctime)s %(levelname)s %(name)s %(message)s"


def log_hook_to(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=log_file, format=LOG_FORMAT, level=logging.INFO, encoding="utf-8")
