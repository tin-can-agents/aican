from pathlib import Path

import pytest
from aican_kernel.adapter import Section
from aican_telemetry_sink.reports import Acknowledged
from aican_telemetry_sink_opentelemetry.adapter import OpenTelemetryAdapter
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.telemetry_sink_conformance import TelemetrySinkConformance

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def without_export(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_TRACES_EXPORTER", "OTEL_METRICS_EXPORTER"):
        monkeypatch.delenv(name, raising=False)


class TestOpenTelemetrySinkConforms(TelemetrySinkConformance, AdapterConformance):
    @pytest.fixture
    def telemetry_sink_adapter(self) -> OpenTelemetryAdapter:
        return OpenTelemetryAdapter()

    @pytest.fixture
    def telemetry_sink_section(self, tmp_path: Path) -> Section:
        return {"directory": str(tmp_path)}

    @pytest.fixture
    def adapter(self, telemetry_sink_adapter: OpenTelemetryAdapter) -> OpenTelemetryAdapter:
        return telemetry_sink_adapter

    @pytest.fixture
    def section(self, telemetry_sink_section: Section) -> Section:
        return telemetry_sink_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def written(directory: Path, retention: int | str, minimum: str = "trace") -> str:
    section = {
        "directory": str(directory),
        "retention": retention,
        "minimum_severity": minimum,
        "attributes": {"aican.language": "en"},
    }
    async with OpenTelemetryAdapter().opened(section, context("telemetry", section)) as telemetry:
        telemetry(Acknowledged(sentence="Let me see.", words="Where are we?", at=0.0))
    return (directory / "logs.jsonl").read_text(encoding="utf-8")


async def test_what_was_reported_is_written_with_the_attributes_of_the_run(tmp_path: Path) -> None:
    text = await written(tmp_path, 3)
    assert ("Let me see." in text, "aican.language" in text) == (True, True)


async def test_the_words_said_are_left_out_at_the_info_severity(tmp_path: Path) -> None:
    assert "Let me see." not in await written(tmp_path, 3, "info")


async def test_the_files_may_be_kept_forever(tmp_path: Path) -> None:
    assert "Let me see." in await written(tmp_path, "forever")


def test_an_unknown_setting_is_a_problem() -> None:
    assert [problem.detail for problem in OpenTelemetryAdapter().problems({"endpoint": "x"})] == ["endpoint"]


def test_it_is_available_everywhere() -> None:
    assert OpenTelemetryAdapter().available()
