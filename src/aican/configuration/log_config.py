import logging
import logging.config
import sys
import traceback
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from types import TracebackType

    from aican.configuration.settings import Retention

LOG_FORMAT: Final = "%(asctime)s %(levelname)s %(name)s %(message)s"


class WholeTracebacks(logging.Formatter):
    @override
    def formatException(
        self, ei: tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]
    ) -> str:
        match ei:
            case (_, BaseException() as error, _):
                whole = traceback.TracebackException.from_exception(error, max_group_depth=sys.maxsize)
                return "".join(whole.format()).removesuffix("\n")
            case _:
                return super().formatException(ei)


def kept_days(retention: Retention) -> int:
    return 0 if retention == "forever" else retention


def default_logging(log_file: Path, kept: int) -> dict[str, object]:
    return {
        "formatters": {"plain": {"class": f"{__name__}.{WholeTracebacks.__name__}", "format": LOG_FORMAT}},
        "handlers": {
            "stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"},
            "file": {
                "class": "aican.libraries.rotation.daily.DailyFile",
                "formatter": "plain",
                "filename": str(log_file),
                "kept": kept,
            },
        },
        "loggers": {"httpx": {"level": "WARNING"}, "stamina": {"level": "ERROR"}},
        "root": {"level": "INFO", "handlers": ["stderr", "file"]},
    }


def logging_of(log_file: Path, retention: Retention, section: Mapping[str, object] | None) -> Mapping[str, object]:
    return default_logging(log_file, kept_days(retention)) if section is None else section


def level_of(config: Mapping[str, object]) -> int:
    match config.get("root"):
        case {"level": int() as level}:
            return level
        case {"level": str() as name}:
            return logging.getLevelNamesMapping().get(name, logging.WARNING)
        case _:
            return logging.WARNING


@dataclass(frozen=True, slots=True, kw_only=True)
class LoggingRefused:
    reason: str


def _configured(config: Mapping[str, object]) -> LoggingRefused | None:
    try:
        logging.config.dictConfig({"version": 1, "disable_existing_loggers": False, **config})
    except ValueError as error:
        return LoggingRefused(reason=f"invalid [logging] section: {error}")
    logging.captureWarnings(capture=True)
    return None


def apply_logging(config: Mapping[str, object]) -> None:
    refused = _configured(config)
    if refused is not None:
        raise SystemExit(refused.reason)


def reapply_logging(config: Mapping[str, object], *, running: Mapping[str, object]) -> LoggingRefused | None:
    refused = _configured(config)
    if refused is not None:
        _ = _configured(running)
    return refused
