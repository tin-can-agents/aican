from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field


class MprisSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    name: Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_.-]*$")] = Field(
        description=(
            "The name of the player on the session bus, what follows `org.mpris.MediaPlayer2.`, such as `vlc`. It must "
            "run already, or be one that the bus starts by itself."
        )
    )
    patience: Annotated[float, Field(gt=0.0)] = Field(
        default=10.0,
        strict=False,
        description="Seconds the player may take to start a track before it is given up.",
    )
