from pathlib import Path

from aican_agent_output_socket.settings import SocketSettings


def test_no_socket_is_chosen_unless_it_is_given() -> None:
    assert SocketSettings.model_validate({}).path is None


def test_the_socket_may_start_from_the_home_directory() -> None:
    assert SocketSettings.model_validate({"path": "~/said.sock"}).path == Path.home() / "said.sock"
