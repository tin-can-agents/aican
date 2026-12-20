import gzip
import shutil
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import TYPE_CHECKING, Literal, final

if TYPE_CHECKING:
    from os import PathLike


def compressed_name(name: str) -> str:
    return f"{name}.gz"


def compress(source: str, destination: str) -> None:
    with Path(source).open("rb") as plain, gzip.open(destination, "wb") as packed:
        shutil.copyfileobj(plain, packed)
    Path(source).unlink()


def backup_count(kept: int | Literal["forever"]) -> int:
    match kept:
        case "forever":
            return 0
        case int() if kept >= 1:
            return kept
        case _:
            message = f'{kept} days kept: give a number of days from 1, or "forever" to keep every day'
            raise ValueError(message)


@final
class DailyFile(TimedRotatingFileHandler):
    def __init__(self, filename: str | PathLike[str], *, kept: int | Literal["forever"]) -> None:
        super().__init__(filename, when="midnight", backupCount=backup_count(kept), encoding="utf-8")
        self.namer = compressed_name
        self.rotator = compress
