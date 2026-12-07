import json
import logging
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel

from aican_assistant_claude_code.hook_log import log_hook_to
from aican_assistant_claude_code.settings import default_spoken_flag

if TYPE_CHECKING:
    from typing import TextIO

logger = logging.getLogger(__name__)

SPEAKING: Final = frozenset({"mcp__voice__reply", "mcp__voice__play", "mcp__voice__end_session"})


class _TurnEvent(BaseModel):
    hook_event_name: str = ""
    tool_name: str = ""
    agent_id: str | None = None
    stop_hook_active: bool = False
    last_assistant_message: str | None = None


class SpokenHookOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.spoken_flag: Path = default_spoken_flag()
        self.reason: str = ""
        self.log_file: Path = Path()


def spoken_hook_options(arguments: list[str] | None) -> SpokenHookOptions:
    parser = ArgumentParser(description="Refuse once the end of a turn whose text Claude did not say.")
    _ = parser.add_argument("--spoken-flag", type=Path, help="the file whose presence says the turn spoke")
    _ = parser.add_argument("--reason", required=True, help="what Claude is told when its turn is refused")
    _ = parser.add_argument(
        "--log-file", type=Path, required=True, help="the bridge's log file, where a failure is written"
    )
    return parser.parse_args(arguments, namespace=SpokenHookOptions())


def _speaks(hook: _TurnEvent) -> bool:
    return hook.hook_event_name == "PostToolUse" and hook.agent_id is None and hook.tool_name in SPEAKING


def _unsaid(hook: _TurnEvent, *, spoken: bool) -> bool:
    return not hook.stop_hook_active and not spoken and bool((hook.last_assistant_message or "").strip())


def _ended(hook: _TurnEvent, *, flag: Path, reason: str) -> str | None:
    spoken = flag.exists()
    flag.unlink(missing_ok=True)
    return json.dumps({"decision": "block", "reason": reason}) if _unsaid(hook, spoken=spoken) else None


def spoken_answer(event: str, *, flag: Path, reason: str) -> str | None:
    hook = _TurnEvent.model_validate_json(event)
    if _speaks(hook):
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
    return _ended(hook, flag=flag, reason=reason) if hook.hook_event_name == "Stop" else None


def main(arguments: list[str] | None = None, *, event: TextIO | None = None) -> None:
    options = spoken_hook_options(arguments)
    log_hook_to(options.log_file)
    try:
        answer = spoken_answer((event or sys.stdin).read(), flag=options.spoken_flag, reason=options.reason)
        if answer is not None:
            _ = sys.stdout.write(answer)
    except Exception:
        logger.exception("the spoken hook failed")
        raise
