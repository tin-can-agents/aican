import logging
import logging.config
import warnings
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from aican.configuration.log_config import (
    LoggingRefused,
    WholeTracebacks,
    apply_logging,
    default_logging,
    level_of,
    logging_of,
    reapply_logging,
)


def close_handlers(logger: logging.Logger) -> None:
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()


@pytest.fixture(autouse=True)
def plain_logging() -> Iterator[None]:
    yield
    logging.captureWarnings(capture=False)
    close_handlers(logging.getLogger())
    logging.config.dictConfig({"version": 1, "disable_existing_loggers": False})


def logged_to(log_file: Path, config: Mapping[str, object]) -> str:
    apply_logging(config)
    logging.getLogger("aican.test").info("a line to find")
    return log_file.read_text(encoding="utf-8")


def file_section(log_file: Path) -> dict[str, object]:
    return {
        "handlers": {"file": {"class": "logging.FileHandler", "filename": str(log_file)}},
        "root": {"level": "INFO", "handlers": ["file"]},
    }


def test_the_default_log_writes_to_the_log_file(tmp_path: Path) -> None:
    log_file = tmp_path / "aican.log"
    assert "INFO aican.test a line to find" in logged_to(log_file, default_logging(log_file, 30))


def test_the_default_log_kept_forever_writes_to_the_log_file(tmp_path: Path) -> None:
    log_file = tmp_path / "aican.log"
    assert "INFO aican.test a line to find" in logged_to(log_file, logging_of(log_file, "forever", None))


def test_the_default_log_is_rotated_daily_keeping_the_days_asked(tmp_path: Path) -> None:
    assert default_logging(tmp_path / "aican.log", 30)["handlers"] == {
        "stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"},
        "file": {
            "class": "aican.libraries.rotation.daily.DailyFile",
            "formatter": "plain",
            "filename": str(tmp_path / "aican.log"),
            "kept": 30,
        },
    }


def test_a_section_without_a_version_applies(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    assert "a line to find" in logged_to(log_file, file_section(log_file))


def test_a_section_keeps_the_loggers_created_before_it(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    _ = logging.getLogger("aican.early")
    apply_logging(file_section(log_file))
    logging.getLogger("aican.early").info("an early line")
    assert "an early line" in log_file.read_text(encoding="utf-8")


def test_warnings_reach_the_log(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    apply_logging(file_section(log_file))
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn("a warning to find", UserWarning, stacklevel=1)
    assert "a warning to find" in log_file.read_text(encoding="utf-8")


def test_an_invalid_section_stops_with_a_message_naming_it() -> None:
    with pytest.raises(SystemExit, match=r"^invalid \[logging\] section: "):
        apply_logging({"handlers": {"broken": {"class": "logging.NoSuchHandler"}}})


BROKEN: dict[str, object] = {"handlers": {"broken": {"class": "logging.NoSuchHandler"}}}


def test_a_reapplied_section_writes_where_it_says(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    _ = reapply_logging(file_section(tmp_path / "after.log"), running=file_section(tmp_path / "before.log"))
    logging.getLogger("aican.test").info("a line to find")
    assert "a line to find" in (tmp_path / "after.log").read_text(encoding="utf-8")


def test_a_valid_section_reapplied_is_not_refused(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    assert reapply_logging(file_section(tmp_path / "after.log"), running=file_section(tmp_path / "before.log")) is None


def reason_of(refused: LoggingRefused | None) -> str:
    return "" if refused is None else refused.reason


def test_an_invalid_section_reapplied_is_refused_with_a_message_naming_it(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    refused = reapply_logging(BROKEN, running=file_section(tmp_path / "before.log"))
    assert reason_of(refused).startswith("invalid [logging] section: ")


def test_an_invalid_section_reapplied_keeps_the_running_log(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    _ = reapply_logging(BROKEN, running=file_section(tmp_path / "before.log"))
    logging.getLogger("aican.test").info("a line to find")
    assert "a line to find" in (tmp_path / "before.log").read_text(encoding="utf-8")


def test_without_a_section_the_default_log_is_used(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "aican.log", 30, None) == default_logging(tmp_path / "aican.log", 30)


def test_the_default_log_keeps_the_days_of_its_retention(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "aican.log", "forever", None) == default_logging(tmp_path / "aican.log", "forever")


def test_a_section_replaces_the_default_log(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "aican.log", 30, file_section(tmp_path / "chosen.log")) == file_section(
        tmp_path / "chosen.log"
    )


def nested(depth: int) -> Exception:
    return ValueError("the cause at the bottom") if depth == 0 else ExceptionGroup("a task group", [nested(depth - 1)])


def logged_error(log_file: Path, error: Exception) -> str:
    apply_logging(default_logging(log_file, 30))
    logging.getLogger("aican.test").error("stopped on an unexpected error", exc_info=error)
    return log_file.read_text(encoding="utf-8")


def test_an_error_nested_deeper_than_ten_task_groups_is_logged_with_its_cause(tmp_path: Path) -> None:
    assert "ValueError: the cause at the bottom" in logged_error(tmp_path / "aican.log", nested(12))


def test_a_record_without_an_error_is_formatted_as_the_standard_library_does() -> None:
    assert WholeTracebacks().formatException((None, None, None)) == logging.Formatter().formatException(
        (None, None, None)
    )


def test_the_level_of_the_log_is_the_level_of_its_root() -> None:
    assert level_of({"root": {"level": "DEBUG", "handlers": []}}) == logging.DEBUG


def test_the_level_of_the_root_may_be_a_number() -> None:
    assert level_of({"root": {"level": 15}}) == 15


def test_the_default_log_is_at_the_info_level(tmp_path: Path) -> None:
    assert level_of(default_logging(tmp_path / "aican.log", 30)) == logging.INFO


def test_a_root_without_a_level_logs_at_the_warning_level_of_the_standard_library() -> None:
    assert level_of({"root": {"handlers": []}}) == logging.WARNING


def test_a_log_without_a_root_logs_at_the_warning_level_of_the_standard_library() -> None:
    assert level_of({"handlers": {}}) == logging.WARNING


def test_a_level_the_standard_library_does_not_name_logs_at_the_warning_level() -> None:
    assert level_of({"root": {"level": "LOUD"}}) == logging.WARNING


def retried(log_file: Path) -> str:
    apply_logging(default_logging(log_file, 30))
    logging.getLogger("stamina").warning("stamina.retry_scheduled")
    return log_file.read_text(encoding="utf-8") if log_file.exists() else ""


def test_the_retries_that_wait_for_a_server_stay_out_of_the_default_log(tmp_path: Path) -> None:
    assert retried(tmp_path / "aican.log") == ""


def asked_over_http(log_file: Path) -> str:
    apply_logging(default_logging(log_file, 30))
    logging.getLogger("httpx").info("HTTP Request: GET https://navidrome.example.org/rest/ping?t=secret")
    return log_file.read_text(encoding="utf-8") if log_file.exists() else ""


def test_the_addresses_asked_over_http_stay_out_of_the_default_log(tmp_path: Path) -> None:
    assert asked_over_http(tmp_path / "aican.log") == ""
