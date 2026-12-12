from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, PositiveFloat


class StreamSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={"description": "A live stream, such as a radio."},
    )

    url: HttpUrl = Field(
        strict=False,
        description=(
            "The address of an HTTP or HTTPS audio stream, such as an Icecast or Shoutcast mount, in any "
            "format FFmpeg reads; it is opened at each hold and closed when the hold ends."
        ),
    )
    timeout: PositiveFloat = Field(
        default=10.0,
        strict=False,
        description=(
            "Seconds the opening of the stream, or any read from it, may take before the rest of the hold "
            "falls silent; a stream that drops is reconnected within as long."
        ),
    )

    @property
    def name(self) -> str:
        return f"{self.url.host}{self.url.path or ''}"
