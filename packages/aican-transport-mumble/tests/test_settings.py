from pathlib import Path
from typing import Final

import pytest
from aican_transport_mumble.settings import MumbleSettings
from pydantic import ValidationError

GIVEN: Final = {"host": "voice.example.org", "password": "secret", "server_certificate": "/etc/aican/server.pem"}


def test_the_settings_given_are_read() -> None:
    assert MumbleSettings.model_validate(GIVEN).host == "voice.example.org"


def test_the_standard_mumble_port_is_the_default() -> None:
    assert MumbleSettings.model_validate(GIVEN).port == 64738


def test_the_bridge_is_called_claude_by_default() -> None:
    assert MumbleSettings.model_validate(GIVEN).username == "claude"


def test_the_server_certificate_comes_as_a_path() -> None:
    assert MumbleSettings.model_validate(GIVEN).server_certificate == Path("/etc/aican/server.pem")


def test_the_port_comes_from_the_environment_as_text() -> None:
    assert MumbleSettings.model_validate({**GIVEN, "port": "64739"}).port == 64739


def test_the_password_is_never_printed() -> None:
    assert "secret" not in repr(MumbleSettings.model_validate(GIVEN))


def test_a_host_must_be_text() -> None:
    with pytest.raises(ValidationError):
        _ = MumbleSettings.model_validate({**GIVEN, "host": 12})


def test_a_setting_the_adapter_does_not_know_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = MumbleSettings.model_validate({**GIVEN, "speaker_certificate_hash": "abc"})


def test_the_people_listened_to_are_read_from_the_table() -> None:
    assert MumbleSettings.model_validate({**GIVEN, "listened": ["abc"]}).listened == frozenset({"abc"})


def test_the_delay_of_the_echo_is_read_from_the_table() -> None:
    assert MumbleSettings.model_validate({**GIVEN, "reference_delay": 0}).reference_delay == 0.0
