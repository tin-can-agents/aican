import logging
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from argparse import ArgumentParser

LOG_FORMAT: Final = "%(asctime)s %(levelname)s %(name)s %(message)s"


def add_log_arguments(parser: ArgumentParser) -> None:
    _ = parser.add_argument(
        "--log-file", type=Path, required=True, help="the bridge's log file, where a failure is written"
    )
    _ = parser.add_argument(
        "--log-level", type=int, required=True, help="the level of the bridge's log, which the hook follows"
    )


def log_hook_to(log_file: Path, level: int) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=log_file, format=LOG_FORMAT, encoding="utf-8")
    logging.getLogger().setLevel(level)
