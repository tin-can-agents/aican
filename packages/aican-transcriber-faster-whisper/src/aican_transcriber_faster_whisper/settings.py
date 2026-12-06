from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field


class FasterWhisperSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    model: str = Field(default="large-v3-turbo", description="The faster-whisper model.")
    revision: str | None = Field(
        default=None,
        description="The commit, branch or tag of the model's Hugging Face repository to download; unset, `main`.",
    )
    device: Literal["auto", "cuda", "cpu"] = Field(default="auto", description="Where the model runs.")
    compute_type: str = Field(
        default="default", description="The precision the model runs at, as CTranslate2 names it."
    )
