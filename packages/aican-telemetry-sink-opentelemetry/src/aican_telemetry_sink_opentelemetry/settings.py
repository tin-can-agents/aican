from pathlib import Path
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class OpenTelemetrySettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    directory: Annotated[Path, Field(strict=False)] = Field(
        default=Path("~/.local/state/aican/telemetry"),
        description=(
            "Where the traces, metrics and events are kept when no OTLP endpoint is set, in "
            "`traces.jsonl`, `metrics.jsonl` and `logs.jsonl`, each rotated at midnight like the log."
        ),
    )
    retention: Annotated[PositiveInt, Field(strict=False)] | Literal["forever"] = Field(
        default=30,
        description=(
            'How many days of those files are kept, as `log_retention` does for the log; `"forever"` deletes none.'
        ),
    )


class HandedSettings(OpenTelemetrySettings):
    attributes: dict[str, str | float | bool] = Field(default_factory=dict)

    @property
    def chosen_directory(self) -> Path | None:
        return self.directory if "directory" in self.model_fields_set else None

    @property
    def days(self) -> int:
        return 0 if self.retention == "forever" else self.retention
