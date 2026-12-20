from collections.abc import Iterator

import pytest
import sentry_sdk
from aican_error_reporter_sentry.adapter import SentryErrorReporterAdapter
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.error_reporter_conformance import ErrorReporterConformance

pytestmark = pytest.mark.anyio

DSN = "https://key@sentry.example.org/1"


@pytest.fixture(autouse=True)
def silenced_afterwards(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    yield
    sentry_sdk.get_client().close()
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    _ = sentry_sdk.init()


class TestSentryConforms(ErrorReporterConformance, AdapterConformance):
    @pytest.fixture
    def error_reporter_adapter(self) -> SentryErrorReporterAdapter:
        return SentryErrorReporterAdapter()

    @pytest.fixture
    def adapter(self, error_reporter_adapter: SentryErrorReporterAdapter) -> SentryErrorReporterAdapter:
        return error_reporter_adapter

    @pytest.fixture
    def section(self) -> Section:
        return {}

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def sending_to() -> object:
    return sentry_sdk.get_client().options.get("dsn") if sentry_sdk.get_client().is_active() else None


async def destination() -> str | None:
    async with SentryErrorReporterAdapter().opened({}, context("error_reporter", {})) as reporter:
        return reporter.destination


async def test_without_a_dsn_no_error_is_reported() -> None:
    assert (await destination(), sending_to()) == (None, None)


async def test_with_a_dsn_the_errors_go_to_sentry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", DSN)
    assert (await destination(), sending_to()) == ("Sentry", DSN)


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in SentryErrorReporterAdapter().problems({"dsn": DSN})] == ["dsn"]


def test_it_is_available_everywhere() -> None:
    assert SentryErrorReporterAdapter().available()
