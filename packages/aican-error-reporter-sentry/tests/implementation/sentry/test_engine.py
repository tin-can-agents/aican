import logging
from collections.abc import Iterator
from typing import TYPE_CHECKING, override

import pytest
import sentry_sdk
from aican_error_reporter_sentry.implementation.sentry.engine import started
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

if TYPE_CHECKING:
    from sentry_sdk._types import Event


class CapturedTransport(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[Envelope] = []

    @override
    def capture_envelope(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)


@pytest.fixture
def sentry(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> Iterator[CapturedTransport]:
    monkeypatch.setenv("SENTRY_DSN", "https://key@sentry.example.org/1")
    caplog.set_level(logging.INFO)
    transport = CapturedTransport()
    started(transport)
    yield transport
    sentry_sdk.get_client().close()
    monkeypatch.delenv("SENTRY_DSN")
    _ = sentry_sdk.init()


def events_of(transport: CapturedTransport) -> list[Event]:
    sentry_sdk.flush()
    return [event for envelope in transport.envelopes if (event := envelope.get_event()) is not None]


def broken(said: str) -> None:
    raise ValueError(len(said))


def log_entries(transport: CapturedTransport) -> list[object]:
    return [event.get("logentry") for event in events_of(transport)]


def failed_with(said: str) -> None:
    logger = logging.getLogger("aican.test")
    logger.info("heard %r", said)
    try:
        broken(said)
    except ValueError:
        logger.exception("stopped on an unexpected error")


def test_an_error_logged_reaches_sentry(sentry: CapturedTransport) -> None:
    failed_with("what the speaker said")
    assert log_entries(sentry) == [
        {"message": "stopped on an unexpected error", "params": [], "formatted": "stopped on an unexpected error"}
    ]


def test_the_lines_logged_before_an_error_do_not_reach_sentry(sentry: CapturedTransport) -> None:
    failed_with("what the speaker said")
    assert "what the speaker said" not in repr(events_of(sentry))
