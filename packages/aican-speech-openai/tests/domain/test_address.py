import pytest
from aican_speech_openai.domain.address import PORT, launches, served_here


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_the_address_the_script_serves_is_here(host: str) -> None:
    assert served_here(host, 8123)


@pytest.mark.parametrize(("host", "port"), [("speech", 8123), ("127.0.0.1", 9), ("127.0.0.1", None), (None, 8123)])
def test_another_address_is_not_the_scripts(host: str | None, port: int | None) -> None:
    assert not served_here(host, port)


def test_the_script_serves_on_port_8123() -> None:
    assert PORT == 8123


@pytest.mark.parametrize("here", [True, False])
def test_unless_asked_a_server_is_launched_only_here(*, here: bool) -> None:
    assert launches(asked=None, here=here) is here


@pytest.mark.parametrize(("asked", "here"), [(True, False), (False, True), (True, True), (False, False)])
def test_a_launch_asked_wins_over_the_address(*, asked: bool, here: bool) -> None:
    assert launches(asked=asked, here=here) is asked
