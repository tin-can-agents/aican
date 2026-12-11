from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from aican_effect_ffmpeg.domain.chain import Compression, Link, Speed


class _Table(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")


class SpeedSettings(_Table):
    effect: Literal["speed"] = Field(description="A change of pace at the same pitch, by FFmpeg's `atempo`.")
    factor: Annotated[float, Field(ge=0.5, le=2.0)] = Field(
        description="The pace, from 0.5 to 2.0: 1.2 speaks a fifth faster at the same pitch (ADR-022)."
    )

    @property
    def link(self) -> Link:
        return Speed(factor=self.factor)


class CompressorSettings(_Table):
    effect: Literal["compressor"] = Field(
        description=(
            "A narrower gap between the loud and the soft parts of a sound, by FFmpeg's `acompressor` (ADR-059)."
        )
    )
    threshold: Annotated[float, Field(ge=-60.0, le=0.0)] = Field(
        default=-20.0, description="Level in dBFS, from -60 to 0, above which the sound is compressed."
    )
    ratio: Annotated[float, Field(ge=1.0, le=20.0)] = Field(
        default=3.0,
        description="How much a level above the threshold is reduced, from 1 to 20: 3 turns 3 dB above into 1.",
    )
    attack: Annotated[float, Field(ge=0.01, le=2000.0)] = Field(
        default=10.0,
        description="Milliseconds, from 0.01 to 2000, the compression takes to set in once the sound is too loud.",
    )
    release: Annotated[float, Field(ge=0.01, le=9000.0)] = Field(
        default=150.0,
        description="Milliseconds, from 0.01 to 9000, the compression takes to let go once the sound is soft again.",
    )
    makeup: Annotated[float, Field(ge=0.0, le=36.0)] = Field(
        default=4.0, description="Gain in dB, from 0 to 36, given back to the whole sound after the compression."
    )

    @property
    def link(self) -> Link:
        return Compression(
            threshold=self.threshold,
            ratio=self.ratio,
            attack=self.attack,
            release=self.release,
            makeup=self.makeup,
        )


type EffectSettings = Annotated[SpeedSettings | CompressorSettings, Field(discriminator="effect")]


class FfmpegSettings(_Table):
    chain: tuple[EffectSettings, ...] = Field(
        default=(),
        strict=False,
        description=(
            "The effects, applied in the order they are written, each a table naming its `effect`: `speed` or "
            "`compressor`. Empty, the sound goes through as it is."
        ),
    )
