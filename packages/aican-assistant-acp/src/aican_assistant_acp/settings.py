from pathlib import Path
from typing import Annotated, ClassVar

from platformdirs import user_state_path
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, JsonValue, NonNegativeFloat, PositiveFloat


def default_directory() -> Path:
    return Path.cwd()


def default_session_file() -> Path:
    return user_state_path("aican") / "acp-session"


class AcpSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    command: str = Field(
        min_length=1,
        description=(
            "The program the bridge launches as its agent, which speaks ACP v1 on its standard input and output, "
            "such as `npx`; a name is looked up in the `PATH`."
        ),
    )
    args: tuple[str, ...] = Field(
        default=(),
        strict=False,
        description="The arguments of the agent's program, such as a pinned package and its options.",
    )
    environment: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Variables added to the agent's environment, such as one that pins its protocol; the agent otherwise "
            "gets only `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` and `USER` from the bridge, and those named in "
            "`inherited`; a variable set here wins over one of the same name passed from the bridge."
        ),
    )
    inherited: tuple[str, ...] = Field(
        default=("XDG_RUNTIME_DIR", "DISPLAY"),
        strict=False,
        description=(
            "The variables of the bridge's own environment passed on to the agent, by name, such as "
            "`XDG_RUNTIME_DIR` for the programs that reach the user's session and `DISPLAY` for those that open a "
            "window, a passphrase prompt among them; a name absent from the bridge's environment is skipped. "
            "`SSH_AUTH_SOCK` lets the agent use your SSH keys, to push or sign for instance, so it is never passed "
            "unless you add it here, and the bridge must then be started with it set. A change needs a restart."
        ),
    )
    directory: Path = Field(
        default_factory=default_directory,
        strict=False,
        description="The working directory of the agent's session; unset, the directory the bridge started in.",
        json_schema_extra={"default": "the directory the bridge started in"},
    )
    tool_title: str = Field(
        default="mcp__{server}__",
        min_length=1,
        description=(
            "How the agent titles a tool of an MCP server the bridge declares to it, up to the tool's own name, "
            "with `{server}` for the server's name: a permission request whose title starts so, followed by a "
            "tool name, is for that server."
        ),
    )
    tool_meta: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "Entries added to the `_meta` of each tool of the bridge's own MCP server, `voice`, for an agent that "
            'reads hints there: `{ "anthropic/alwaysLoad" = true }` keeps Claude Code from deferring them.'
        ),
    )
    session_file: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] = Field(
        default_factory=default_session_file,
        description=(
            "Where the bridge keeps the id of the agent's session, so that a restart reloads the conversation from "
            "the agent's disk; without it, or when the agent cannot reload it, a new session starts and the bridge "
            "says so."
        ),
        json_schema_extra={"default": "~/.local/state/aican/acp-session"},
    )
    foreground_limit: NonNegativeFloat = Field(
        default=3.0,
        strict=False,
        description=(
            "The longest a command the main agent runs in its shell may hold the conversation, in seconds: a "
            "command run in the foreground without a timeout, or with a longer one, is refused, and the agent is "
            "told to run it in the background or hand it to a sub-agent; the commands of its sub-agents and those "
            "run in the background are not limited. 0 sets no limit. Only the commands whose permission the agent "
            "asks the bridge are checked. A change needs a restart."
        ),
    )
    settings: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "Settings of the agent's Claude Code session, under the names of Claude Code's `settings.json`, sent "
            "as they are in the `_meta.claudeCode.options.settings` of the session that `claude-agent-acp` opens, "
            "where they override the user's own Claude Code settings for this session only, such as "
            "`{ autoCompactEnabled = true, autoCompactWindow = 200000 }`. Empty, nothing is sent. A change needs a "
            "restart."
        ),
    )
    unanswered_after: PositiveFloat = Field(
        default=10.0,
        strict=False,
        description=(
            "Seconds after words reach the agent with nothing heard from it yet, before the bridge says that it "
            "does not answer and stops the hold music."
        ),
    )
