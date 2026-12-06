from pathlib import Path
from typing import Annotated, ClassVar, Literal

from aican_recording.settings import DEFAULT_JITTER, DEFAULT_RETENTION
from platformdirs import user_state_path
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveInt


class FilesSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    directory: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] = Field(
        default=user_state_path("aican") / "recordings",
        description=(
            "Where the takes are written, one WAV file each, in a folder per day, named after the moment "
            "the take started, to the millisecond, and its stream: `YYYY-MM-DD/HHMMSS.mmm-heard.wav` or "
            "`-played.wav`. The folders are made readable by you only."
        ),
        json_schema_extra={"default": "~/.local/state/aican/recordings"},
    )
    heard: bool = Field(
        default=True,
        strict=False,
        description=(
            "Keeps what the bridge hears from the speaker, as it arrives, including the sounds voice "
            "detection dismisses."
        ),
    )
    played: bool = Field(
        default=True,
        strict=False,
        description=(
            "Keeps what the bridge sends: its voice, the acknowledgements, the clips, the hold music and "
            "the tools' sound, mixed, on the same clock as what it hears."
        ),
    )


class HandedSettings(FilesSettings):
    retention: PositiveInt | Literal["forever"] = DEFAULT_RETENTION
    jitter: NonNegativeFloat = DEFAULT_JITTER
