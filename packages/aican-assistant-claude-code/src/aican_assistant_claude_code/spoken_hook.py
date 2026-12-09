import json
import logging
import sys
from argparse import ArgumentParser, Namespace
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from aican_assistant_claude_code.hook_log import add_log_arguments, log_hook_to
from aican_assistant_claude_code.json_object import flag_in, object_of, optional_text_in, text_in

if TYPE_CHECKING:
    from typing import TextIO

logger = logging.getLogger(__name__)

SPEAKING: Final = frozenset({"mcp__voice__reply", "mcp__voice__play", "mcp__voice__end_session"})
WORK_ENDS: Final = ("<task-notification>", "<agent-message ")


@dataclass(frozen=True, slots=True, kw_only=True)
class _TurnEvent:
    hook_event_name: str
    tool_name: str
    agent_id: str | None
    prompt: str
    stop_hook_active: bool
    last_assistant_message: str | None


def _turn_event(event: str) -> _TurnEvent:
    fields = object_of(event)
    return _TurnEvent(
        hook_event_name=text_in(fields, "hook_event_name"),
        tool_name=text_in(fields, "tool_name"),
        agent_id=optional_text_in(fields, "agent_id"),
        prompt=text_in(fields, "prompt"),
        stop_hook_active=flag_in(fields, "stop_hook_active"),
        last_assistant_message=optional_text_in(fields, "last_assistant_message"),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnFlags:
    spoken: Path
    result: Path


class SpokenHookOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.spoken_flag: Path = Path()
        self.result_flag: Path = Path()
        self.reason: str = ""
        self.result_reason: str = ""
        self.log_file: Path = Path()
        self.log_level: int = 0


def spoken_hook_options(arguments: list[str] | None) -> SpokenHookOptions:
    parser = ArgumentParser(
        description="Refuse once the end of a turn whose text Claude did not say, or that a work's end opened."
    )
    _ = parser.add_argument(
        "--spoken-flag", type=Path, required=True, help="the file whose presence says the turn spoke"
    )
    _ = parser.add_argument(
        "--result-flag", type=Path, required=True, help="the file whose presence says the end of a work opened the turn"
    )
    _ = parser.add_argument("--reason", required=True, help="what Claude is told when its turn is refused")
    _ = parser.add_argument(
        "--result-reason",
        required=True,
        help="what Claude is told when a turn that the end of a work opened is refused",
    )
    add_log_arguments(parser)
    return parser.parse_args(arguments, namespace=SpokenHookOptions())


def _speaks(hook: _TurnEvent) -> bool:
    return hook.hook_event_name == "PostToolUse" and hook.agent_id is None and hook.tool_name in SPEAKING


def _opens_on_a_work_end(prompt: str) -> bool:
    return any(line.startswith(WORK_ENDS) for line in prompt.splitlines())


def _marked(flag: Path, *, mark: bool) -> None:
    if mark:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
    else:
        flag.unlink(missing_ok=True)


def _block(reason: str) -> str:
    return json.dumps({"decision": "block", "reason": reason})


def _ended(hook: _TurnEvent, *, flags: TurnFlags, reason: str, result_reason: str) -> str | None:
    spoken = flags.spoken.exists()
    result = flags.result.exists()
    _marked(flags.spoken, mark=False)
    _marked(flags.result, mark=False)
    if hook.stop_hook_active or spoken:
        return None
    if result:
        return _block(result_reason)
    return _block(reason) if (hook.last_assistant_message or "").strip() else None


def spoken_answer(event: str, *, flags: TurnFlags, reason: str, result_reason: str) -> str | None:
    hook = _turn_event(event)
    match hook.hook_event_name:
        case "UserPromptSubmit":
            _marked(flags.spoken, mark=False)
            _marked(flags.result, mark=_opens_on_a_work_end(hook.prompt))
        case "Stop":
            return _ended(hook, flags=flags, reason=reason, result_reason=result_reason)
        case _ if _speaks(hook):
            _marked(flags.spoken, mark=True)
        case _:
            pass
    return None


def main(arguments: list[str] | None = None, *, event: TextIO | None = None) -> None:
    options = spoken_hook_options(arguments)
    log_hook_to(options.log_file, options.log_level)
    try:
        read = (event or sys.stdin).read()
        logger.debug("the spoken hook read %s", read)
        flags = TurnFlags(spoken=options.spoken_flag, result=options.result_flag)
        answer = spoken_answer(read, flags=flags, reason=options.reason, result_reason=options.result_reason)
        if answer is not None:
            logger.debug("the spoken hook answered %s", answer)
            _ = sys.stdout.write(answer)
    except Exception:
        logger.exception("the spoken hook failed")
        raise
