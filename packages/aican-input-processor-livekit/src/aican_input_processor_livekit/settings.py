from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field


class LiveKitSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": "The processing of LiveKit, which cancels the echo of what the bridge plays."
        },
    )

    stream_delay: Annotated[float, Field(ge=0.0, le=0.5)] = Field(
        default=0.18,
        description=(
            "The seconds WebRTC is told the echo comes after the reference it is handed, up to the 0.5 "
            "it accepts; with the `reference_delay` of the transport's table, the whole delay of the echo."
        ),
    )
    delay_estimator: Literal["pyroomacoustics", "none"] = Field(
        default="pyroomacoustics",
        description=(
            "What estimates the delay of the echo, so that the bridge follows it: `pyroomacoustics`, which "
            "correlates what is heard with what was played with GCC-PHAT, or `none`, which keeps the "
            "`reference_delay` of the transport's table."
        ),
    )

    @property
    def estimates_the_delay(self) -> bool:
        return self.delay_estimator == "pyroomacoustics"
