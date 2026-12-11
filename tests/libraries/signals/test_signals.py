import os
import signal
import subprocess
import sys
from collections.abc import Generator
from contextlib import contextmanager

import pytest

from aican.libraries.signals.signals import catches


@contextmanager
def handled(number: signal.Signals) -> Generator[None]:
    previous = signal.signal(number, lambda _number, _frame: None)
    yield
    _ = signal.signal(number, previous)


def test_a_signal_the_process_handles_is_caught() -> None:
    with handled(signal.SIGUSR1):
        assert catches(os.getpid(), signal.SIGUSR1)


@pytest.mark.parametrize("number", [signal.SIGUSR2, signal.SIGKILL])
def test_a_signal_the_process_does_not_handle_is_not_caught(number: signal.Signals) -> None:
    with handled(signal.SIGUSR1):
        assert not catches(os.getpid(), number)


def ended() -> int:
    with subprocess.Popen([sys.executable, "-c", ""]) as process:
        _ = process.wait()
    return process.pid


def test_a_process_that_has_ended_catches_nothing() -> None:
    assert not catches(ended(), signal.SIGUSR1)
