from typing import ClassVar

from aican_transport.settings import DEFAULT_REFERENCE_DELAY, LISTENED, REFERENCE_DELAY
from pydantic import BaseModel, ConfigDict, Field


class PipeWireSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    capture: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "Name of the PipeWire node heard, as JACK shows it before the colon of its ports, such as the "
            "source of module-echo-cancel. Unset, the system's default source, followed as it changes."
        ),
    )
    playback: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "Name of the PipeWire node played to, as JACK shows it before the colon of its ports, such as "
            "the sink of module-echo-cancel. Unset, the system's default sink, followed as it changes."
        ),
    )
    buffer: int = Field(
        default=20,
        ge=0,
        multiple_of=10,
        description=(
            "Milliseconds of sound pulled ahead of the device beyond one period of it, a whole multiple of "
            "10: more survives a longer pause of the bridge, less is heard sooner."
        ),
    )
    queue: int = Field(
        default=256,
        ge=1,
        description="Frames held for the bridge; beyond, the oldest is dropped and an Overrun counts it.",
    )
    listened: frozenset[str] = Field(default=frozenset(), strict=False, description=LISTENED)
    reference_delay: float = Field(default=DEFAULT_REFERENCE_DELAY, ge=0, strict=False, description=REFERENCE_DELAY)
