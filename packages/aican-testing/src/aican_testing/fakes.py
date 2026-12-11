from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from aican_kernel.problems import Category, Problem
from aican_transcriber.transcript import Transcript
from pydantic import BaseModel, ConfigDict, Field, ValidationError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping, Sequence

    from aican_encoder.ports import Encoder, Scores
    from aican_kernel.adapter import Context, Schema, Section
    from aican_transcriber.ports import Transcriber
    from aican_turn_detector.ports import TurnDetector
    from aican_voice_detector.ports import VoiceDetector


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeAdapter[S: BaseModel, P]:
    settings: type[S]
    port: Callable[[S], P]

    @property
    def schema(self) -> Schema:
        return self.settings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = self.settings.model_validate(dict(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[P]:
        yield self.port(self.settings.model_validate(dict(section)))


class EncoderSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    score: float = Field(default=1.0, description="What a route scores for one of its own examples.")


class VoiceDetectorSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    threshold: float = Field(default=0.5, description="The probability from which a sound counts as voice.")


class TurnDetectorSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    short_pause: float = Field(default=0.2, description="The pause after which the end of the turn is judged.")
    unfinished_silence: float = Field(default=2.0, description="The silence that ends an unfinished turn.")
    threshold: float = Field(default=0.5, description="The probability above which the turn counts as finished.")


class TranscriberSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    text: str = Field(default="Hello.", description="What every sound is heard as.")


def _full_scale(pcm: bytes) -> float:
    return 1.0 if any(pcm) else 0.0


@dataclass(frozen=True, slots=True)
class FakeEncoder:
    settings: EncoderSettings

    def scorer(self, examples: Sequence[Sequence[str]], /) -> Scores:
        return lambda text: [self.settings.score if text in route else 0.0 for route in examples]


@dataclass(frozen=True, slots=True)
class FakeVoiceDetector:
    settings: VoiceDetectorSettings

    @property
    def threshold(self) -> float:
        return self.settings.threshold

    def probability(self, pcm: bytes, _rate: int, /) -> float:
        return _full_scale(pcm)


@dataclass(frozen=True, slots=True)
class FakeTurnDetector:
    settings: TurnDetectorSettings

    @property
    def short_pause(self) -> float:
        return self.settings.short_pause

    @property
    def unfinished_silence(self) -> float:
        return self.settings.unfinished_silence

    @property
    def threshold(self) -> float:
        return self.settings.threshold

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.hearing.turn_threshold": self.threshold}

    def probability(self, pcm: bytes, _rate: int, /) -> float:
        return _full_scale(pcm)


@dataclass(frozen=True, slots=True)
class FakeTranscriber:
    settings: TranscriberSettings

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.fake.text": self.settings.text}

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(
            text=self.settings.text, scores=f"{len(pcm)} bytes at {rate} Hz in {language}", confidence=None
        )


def fake_encoder() -> FakeAdapter[EncoderSettings, Encoder]:
    return FakeAdapter(settings=EncoderSettings, port=FakeEncoder)


def fake_voice_detector() -> FakeAdapter[VoiceDetectorSettings, VoiceDetector]:
    return FakeAdapter(settings=VoiceDetectorSettings, port=FakeVoiceDetector)


def fake_turn_detector() -> FakeAdapter[TurnDetectorSettings, TurnDetector]:
    return FakeAdapter(settings=TurnDetectorSettings, port=FakeTurnDetector)


def fake_transcriber() -> FakeAdapter[TranscriberSettings, Transcriber]:
    return FakeAdapter(settings=TranscriberSettings, port=FakeTranscriber)
