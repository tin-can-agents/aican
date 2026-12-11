from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aican_turn_detector_smart_turn.domain.judgement import outlasts


class SmartTurnSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    model: str = Field(
        default="pipecat-ai/smart-turn-v3", description="The Hugging Face repository of Smart Turn's model."
    )
    file: str = Field(default="smart-turn-v3.2-cpu.onnx", description="The ONNX file in that repository.")
    revision: str = Field(
        default="f766f81d3cfdf7737ac64aad813d91bbfd56bf93",
        description="The commit, branch or tag of the repository to download.",
    )
    short_pause: float = Field(
        default=0.2,
        description=(
            "The pause after which Smart Turn is asked whether you have finished, shorter than `end_of_turn.silence`."
        ),
    )
    unfinished_silence: float = Field(
        default=2.0,
        description=(
            "The silence that ends a sentence Smart Turn judged unfinished, longer than "
            "`end_of_turn.silence`, so a pause mid-thought does not cut it."
        ),
    )
    turn_threshold: float = Field(default=0.5, description="The probability above which the turn counts as finished.")

    @model_validator(mode="after")
    def _an_unfinished_turn_waits_longer_than_the_short_pause(self) -> Self:
        if not outlasts(self.unfinished_silence, self.short_pause):
            message = "unfinished_silence must be longer than short_pause"
            raise ValueError(message)
        return self
