from pathlib import Path
from typing import Annotated, ClassVar, Final

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
)

REQUEST_PARAMETERS: Final = frozenset(
    {
        "additional_directories",
        "config_options",
        "cwd",
        "mcp_servers",
        "session_id",
        "system_prompt",
    }
)


def _no_parameter_of_the_requests(meta: dict[str, JsonValue]) -> dict[str, JsonValue]:
    named = sorted(REQUEST_PARAMETERS.intersection(meta))
    if named:
        message = f"session_meta names a parameter of the requests that open the session: {', '.join(named)}"
        raise ValueError(message)
    return meta


def default_directory() -> Path:
    return Path.cwd()


class AcpSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "An agent reached over ACP."},
    )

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
        default=Path("~/.local/state/aican/acp-session"),
        description=(
            "Where the bridge keeps the id of the agent's session, so that a restart reloads the conversation from "
            "the agent's disk; without it, or when the agent cannot reload it, a new session starts and the bridge "
            "says so."
        ),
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
    session_meta: Annotated[dict[str, JsonValue], AfterValidator(_no_parameter_of_the_requests)] = Field(
        default_factory=dict,
        description=(
            "The `_meta` of the requests that open the agent's session, `session/new`, `session/load` and "
            "`session/resume`, sent as it is: the bridge reads none of it and sets nothing by default, since its "
            "keys belong to each agent. `claude-agent-acp` takes the settings of the session it opens in "
            "`claudeCode.options.settings`, over the user's own Claude Code settings, such as "
            "`{ claudeCode = { options = { settings = { autoCompactEnabled = true, autoCompactWindow = 200000 } "
            "} } }`. A key named after a parameter of these requests, such as `system_prompt`, is refused. Empty, no "
            "`_meta` is sent. A change needs a restart."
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
    unsaid_ratio: PositiveInt = Field(
        default=3,
        strict=False,
        description=(
            "How many times what the agent says aloud in a turn the text it writes in the same turn may reach "
            "before the bridge reminds it, once, to say what it wrote: a turn that says nothing is reminded of any "
            "text it writes. A reload applies it from the next answer of the agent."
        ),
    )
    unsaid_floor: NonNegativeInt = Field(
        default=120,
        strict=False,
        description=(
            "The characters of text the agent may write in a turn where it says something aloud without being "
            "reminded, however short what it says, so that a short note beside a short reply ends the turn; past "
            "it, `unsaid_ratio` decides. A reload applies it from the next answer of the agent."
        ),
    )

    relaunches: NonNegativeInt = Field(
        default=2,
        strict=False,
        description=(
            "How many more times the bridge launches the agent when it dies before its session is open, such as "
            "while it resumes the saved one: each launch resumes the same session again, and a new one starts only "
            "if the agent refuses it. Past them, the bridge says that the agent could not start and stays in the "
            "channel. 0 launches it only once. A change needs a restart."
        ),
    )
    relaunch_after: NonNegativeFloat = Field(
        default=1.0,
        strict=False,
        description=(
            "Seconds the bridge waits, after the agent died before its session was open, before it launches it "
            "again. A change needs a restart."
        ),
    )

    @property
    def chosen_session_file(self) -> Path | None:
        return self.session_file if "session_file" in self.model_fields_set else None
