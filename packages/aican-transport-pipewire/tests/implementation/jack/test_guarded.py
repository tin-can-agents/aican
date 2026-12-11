import pytest
from aican_transport_pipewire.implementation.jack.guarded import Guarded


class Process:
    def __init__(self) -> None:
        self.frames: list[int] = []

    def __call__(self, frames: int) -> None:
        self.frames.append(frames)


NO_LOOP = "no event loop in this thread"


def broken(_frames: int) -> None:
    raise RuntimeError(NO_LOOP)


class Told:
    def __init__(self) -> None:
        self.reasons: list[str] = []

    def __call__(self, reason: str) -> None:
        self.reasons.append(reason)


def twice(guarded: Guarded) -> Guarded:
    guarded(256)
    guarded(256)
    return guarded


def test_a_callback_that_works_runs_each_cycle() -> None:
    process = Process()
    _ = twice(Guarded(process, Told()))
    assert process.frames == [256, 256]


def test_a_callback_that_works_tells_nothing() -> None:
    told = Told()
    _ = twice(Guarded(Process(), told))
    assert told.reasons == []


def test_a_failing_callback_is_told_once_with_its_error() -> None:
    told = Told()
    _ = twice(Guarded(broken, told))
    assert told.reasons == ["the audio callback failed: RuntimeError: no event loop in this thread"]


def test_a_failing_callback_is_logged_with_its_traceback(caplog: pytest.LogCaptureFixture) -> None:
    _ = twice(Guarded(broken, Told()))
    assert [record.exc_info is not None for record in caplog.records] == [True]
