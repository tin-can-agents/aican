from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

DEFAULT_URL: Final = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "4c00cd14be0ff5b8bd6846a6eec72741aac837f2/src/silero_vad/data/silero_vad.onnx"
)
DEFAULT_HASH: Final = "sha256:597d30b3ec076608d059477bb14cfeffdf951bf5cae370d38f65d33bbfe82004"


class SileroSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    url: HttpUrl = Field(
        default=HttpUrl(DEFAULT_URL), description="Where Silero's model is downloaded from on first start."
    )
    hash: str = Field(
        default=DEFAULT_HASH,
        description="The hash the download must match, in pooch's `algorithm:digest` form, or the start stops.",
    )
    voice_probability: float = Field(
        default=0.5,
        description=(
            "The probability, as Silero scores it, from which a sound counts as voice, if it is also loud enough."
        ),
    )
