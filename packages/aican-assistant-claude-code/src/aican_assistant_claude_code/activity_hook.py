import logging
import sys
from argparse import ArgumentParser, Namespace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from aican_assistant_claude_code.activity import news_of, tell_bridge
from aican_assistant_claude_code.hook_log import log_hook_to
from aican_assistant_claude_code.settings import default_activity_socket

if TYPE_CHECKING:
    from typing import TextIO

logger = logging.getLogger(__name__)


class ActivityHookOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.socket: Path = default_activity_socket()
        self.log_file: Path = Path()


def activity_hook_options(arguments: list[str] | None) -> ActivityHookOptions:
    parser = ArgumentParser(description="Tell the bridge what Claude Code and its agents do.")
    _ = parser.add_argument("--socket", type=Path, help="the bridge's activity socket")
    _ = parser.add_argument(
        "--log-file", type=Path, required=True, help="the bridge's log file, where a failure is written"
    )
    return parser.parse_args(arguments, namespace=ActivityHookOptions())


def main(arguments: list[str] | None = None, *, event: TextIO | None = None) -> None:
    options = activity_hook_options(arguments)
    log_hook_to(options.log_file)
    try:
        news = news_of((event or sys.stdin).read(), at=datetime.now().astimezone())
        if news is not None:
            tell_bridge(options.socket, news)
    except Exception:
        logger.exception("the activity hook failed")
        raise
