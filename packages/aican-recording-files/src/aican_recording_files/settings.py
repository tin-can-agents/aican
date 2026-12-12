from pathlib import Path
from typing import Annotated, ClassVar, Literal

from aican_recording.settings import DEFAULT_JITTER, DEFAULT_RETENTION
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveInt


class FilesSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "The recording that writes what the bridge hears and plays as WAV files."},
    )

    directory: Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)] = Field(
        default=Path("~/.local/state/aican/recordings"),
        description=(
            "Where the takes are written, one WAV file each, in a folder per day, named after the moment "
            "the take started, to the millisecond, and its stream: `YYYY-MM-DD/HHMMSS.mmm-heard.wav` or "
            "`-played.wav`. The folders are made readable by you only."
        ),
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

    @property
    def chosen_directory(self) -> Path | None:
        return self.directory if "directory" in self.model_fields_set else None


class HandedSettings(FilesSettings):
    retention: PositiveInt | Literal["forever"] = DEFAULT_RETENTION
    jitter: NonNegativeFloat = DEFAULT_JITTER

    @property
    def days(self) -> int | None:
        return None if self.retention == "forever" else self.retention
