from typing import TYPE_CHECKING, Annotated, ClassVar, Final, Literal

from aican_acknowledgement.settings import HANDED
from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt

from aican_acknowledgement_claude_code.domain.session import ClaudeCodeSetup

if TYPE_CHECKING:
    from collections.abc import Mapping

GRACE: Final = 5.0

type ClaudeModel = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9.-]*(\[1m\])?$")]
type Effort = Literal["low", "medium", "high", "xhigh", "max"]


class ClaudeCodeSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": (
                "The acknowledgement a Claude model writes, a short sentence, with the sentence of the adapter "
                "named in `fallback` when it has nothing to say in time (ADR-057)."
            )
        },
    )

    wait: NonNegativeFloat = Field(
        default=0.6,
        description=(
            "Seconds your words wait, once they are ready to reach Claude, for the written sentence to be "
            "voiced, before the fallback's sentence is said instead; your words reach Claude that much later "
            "at most."
        ),
    )
    routed: list[str] = Field(
        default=["stop", "end"],
        description="The routes whose words always get the fallback's sentence, never a written one.",
    )
    model: ClaudeModel = Field(
        default="haiku",
        description="The model that writes the acknowledgements, an alias such as `haiku` or a full name.",
    )
    effort: Effort = Field(default="low", description="The effort of that model, with its thinking turned off.")
    executable: str = Field(
        default="claude",
        description=(
            "The Claude Code program, found on the `PATH` and run as it is, logged in to a Claude subscription: "
            "a session that an API key would pay for is refused, and no key or token is ever given to it."
        ),
    )
    turns: PositiveInt = Field(
        default=5,
        description=(
            "How many acknowledgements a Claude Code session writes before a spare one, already warmed by a "
            "first turn, takes over, so that what it wrote before weighs little on what it writes next."
        ),
    )
    timeout: PositiveFloat = Field(
        default=15.0,
        description="Seconds a warm session has to answer a turn before it is ended and replaced.",
    )
    warm_up_timeout: PositiveFloat = Field(
        default=15.0,
        description="Seconds a new session has to start and answer its first turn before it is ended and tried again.",
    )
    retry: PositiveFloat = Field(
        default=30.0, description="Seconds before a session that could not start or warm up is tried again."
    )


class Wording(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="ignore")

    prompt: str | None = None
    warm_up: str | None = None


def own(section: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in section.items() if key not in HANDED}


def setup_of(settings: ClaudeCodeSettings, wording: Wording) -> ClaudeCodeSetup | None:
    if wording.prompt is None or wording.warm_up is None:
        return None
    return ClaudeCodeSetup(
        executable=settings.executable,
        model=settings.model,
        effort=settings.effort,
        prompt=wording.prompt,
        warm_up=wording.warm_up,
        turns=settings.turns,
        timeout=settings.timeout,
        warm_up_timeout=settings.warm_up_timeout,
        retry=settings.retry,
        grace=GRACE,
    )
