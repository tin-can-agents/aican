import pytest
from aican_tool_call_dbus.domain.failures import reason_of


@pytest.mark.parametrize(
    "error", ["org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner"]
)
def test_an_application_not_on_the_bus_is_to_be_launched(error: str) -> None:
    assert reason_of(error, "no such name") == "the application is not running: launch it first"


def test_another_error_is_said_with_its_text() -> None:
    assert reason_of("org.example.Error.Broken", "broken") == "org.example.Error.Broken: broken"
