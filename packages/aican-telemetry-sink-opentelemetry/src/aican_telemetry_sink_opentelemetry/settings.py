from pathlib import Path
from typing import Annotated, ClassVar, Literal

from platformdirs import user_state_path
from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class OpenTelemetrySettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    directory: Annotated[Path, Field(strict=False)] = Field(
        default=user_state_path("aican") / "telemetry",
        description=(
            "Where the traces, metrics and events are kept when no OTLP endpoint is set, in "
            "`traces.jsonl`, `metrics.jsonl` and `logs.jsonl`, each rotated at midnight like the log."
        ),
        json_schema_extra={"default": "~/.local/state/aican/telemetry"},
    )
    retention: Annotated[PositiveInt, Field(strict=False)] | Literal["forever"] = Field(
        default=30,
        description=(
            'How many days of those files are kept, as `log_retention` does for the log; `"forever"` deletes none.'
        ),
    )


class HandedSettings(OpenTelemetrySettings):
    attributes: dict[str, str | float | bool] = Field(default_factory=dict)
