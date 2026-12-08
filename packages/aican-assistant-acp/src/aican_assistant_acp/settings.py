from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


def default_directory() -> Path:
    return Path.cwd()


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
            "gets only `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` and `USER` from the bridge."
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
    unanswered_after: PositiveFloat = Field(
        default=10.0,
        strict=False,
        description=(
            "Seconds after words reach the agent with nothing heard from it yet, before the bridge says that it "
            "does not answer and stops the hold music."
        ),
    )
