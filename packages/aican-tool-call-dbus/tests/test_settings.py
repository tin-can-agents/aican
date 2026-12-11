import pytest
from aican_tool_call_dbus.settings import DbusSettings
from pydantic import ValidationError


def test_an_application_has_five_seconds_to_answer_unless_set() -> None:
    assert DbusSettings().timeout == 5.0


def test_no_time_to_answer_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = DbusSettings(timeout=0.0)
