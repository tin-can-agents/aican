from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from aican_effect_ffmpeg.domain.chain import Compression, Link, Loudness, Speed


class _Table(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")


class LoudnessSettings(_Table):
    effect: Literal["loudness"] = Field(
        description=(
            "One loudness for every sound, measured as EBU R128 says, by FFmpeg's `ebur128`: a whole clip by itself, "
            "a sound heard as it arrives by all that came before it. The first one is heard once it is whole, or three "
            "seconds long, so a live channel would lose the start of its first sound."
        )
    )
    target: Annotated[float, Field(ge=-40.0, le=-10.0)] = Field(
        default=-23.0,
        description=(
            "The integrated loudness, in LUFS from -40 to -10: -23, EBU R128's, leaves the peaks the room they "
            "need. Louder is the gain of the channel, which clips nothing."
        ),
    )

    @property
    def link(self) -> Link:
        return Loudness(target=self.target)


class SpeedSettings(_Table):
    effect: Literal["speed"] = Field(
        description=(
            "A change of pace at the same pitch, by FFmpeg's `atempo`; on a live channel, such as the programs', the "
            "sound would run short, or fall behind."
        )
    )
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


type EffectSettings = Annotated[LoudnessSettings | SpeedSettings | CompressorSettings, Field(discriminator="effect")]


class FfmpegSettings(_Table):
    chain: tuple[EffectSettings, ...] = Field(
        default=(),
        strict=False,
        description=(
            "The effects, applied in the order they are written, each a table naming its `effect`: "
            "`loudness`, `speed` or `compressor`. Empty, the sound goes through as it is."
        ),
    )
