from pathlib import Path
from typing import Annotated, ClassVar, Final

from platformdirs import user_config_path, user_runtime_path
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat

APP_NAME: Final = "aican"

type ClaudeModel = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9.-]*(\[1m\])?$")]


def default_stop_flag() -> Path:
    return user_runtime_path(APP_NAME) / "stop"


def default_spoken_flag() -> Path:
    return user_runtime_path(APP_NAME) / "spoken"


def default_result_flag() -> Path:
    return user_runtime_path(APP_NAME) / "result"


def default_activity_socket() -> Path:
    return user_runtime_path(APP_NAME) / "activity.sock"


class ClaudeCodeSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    model: ClaudeModel | None = Field(
        default=None,
        description=(
            "The model of the Claude Code session that talks to you, an alias such as `sonnet` or a full "
            "name, passed as the `model` key of the settings `aican-claude-settings` writes; "
            "unset, Claude Code picks it from its own settings. `/model` still changes it during the "
            "session (ADR-025)."
        ),
    )
    subagent_model: ClaudeModel | None = Field(
        default=None,
        description=(
            "The model of the background agents that get none another way, passed as "
            "`CLAUDE_CODE_SUBAGENT_MODEL`; unset, they run on the session's model. A model Claude passes "
            "when it starts an agent, or an agent's own `model` field, wins over it."
        ),
    )
    unanswered_after: PositiveFloat = Field(
        default=10.0,
        strict=False,
        description=(
            "Seconds after words reach a Claude Code none of whose hooks has been heard yet, before the "
            "bridge says that it does not answer and stops the hold music."
        ),
    )
    claude_pid: int | None = Field(
        default=None,
        strict=False,
        description=(
            "The Claude Code process the bridge ends after a goodbye; `claude-voice.sh` sets it through "
            "`AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`. Without it, `end_session` says goodbye "
            "and leaves the session open."
        ),
    )
    activity_socket: Path = Field(
        default_factory=default_activity_socket,
        strict=False,
        description=(
            "The Unix socket where `aican-activity-hook` tells the bridge whether Claude works and"
            " which agents start, act or finish; a Unix socket path holds at most 107 bytes."
        ),
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/activity.sock"},
    )
    instructions_file: Path = Field(
        default=user_config_path(APP_NAME) / "instructions.md",
        strict=False,
        description="What Claude is told about the channel; when the file is missing, the language's defaults apply.",
        json_schema_extra={"default": "~/.config/aican/instructions.md"},
    )
    stop_flag: Path = Field(
        default_factory=default_stop_flag,
        strict=False,
        description="The file whose presence makes `aican-tool-hook` refuse Claude's tools after a stop.",
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/stop"},
    )
    spoken_flag: Path = Field(
        default_factory=default_spoken_flag,
        strict=False,
        description=(
            "The file `aican-spoken-hook` creates when the main agent speaks during a turn and removes when "
            "the turn ends, to refuse once a turn whose text was not said."
        ),
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/spoken"},
    )
    result_flag: Path = Field(
        default_factory=default_result_flag,
        strict=False,
        description=(
            "The file `aican-spoken-hook` creates when the end of a background work opens a turn and removes "
            "when the turn ends, to refuse once such a turn that said nothing."
        ),
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/result"},
    )
