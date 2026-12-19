from pathlib import Path
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from aican_telemetry_sink_opentelemetry.domain.severities import Level, Severity, severity_named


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
    minimum_severity: Level = Field(
        default="info",
        description=(
            "The lowest severity of OpenTelemetry an event is kept at, written to the files or exported alike; "
            "the events below it are dropped. The events that hold the words said or written word for word are "
            '`"trace"` or `"debug"`, so the default `"info"` keeps none of them.'
        ),
    )


class HandedSettings(OpenTelemetrySettings):
    attributes: dict[str, str | float | bool] = Field(default_factory=dict)

    @property
    def chosen_directory(self) -> Path | None:
        return self.directory if "directory" in self.model_fields_set else None

    @property
    def minimum(self) -> Severity:
        return severity_named(self.minimum_severity)

    @property
    def days(self) -> int:
        return 0 if self.retention == "forever" else self.retention
