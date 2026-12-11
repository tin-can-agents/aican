import pytest
from aican_tool_watch_dbus.domain.signals import Followed, Signal, followed_members, signal

BUS = "org.freedesktop.DBus"
PROPERTIES = "org.freedesktop.DBus.Properties"
STATUS = Followed("org.example.Player", "Status")
VOLUME = Followed("org.example.Player", "Volume")


def test_the_bus_tells_the_owner_of_a_name() -> None:
    assert signal(BUS, BUS, "NameOwnerChanged") is Signal.OWNER_CHANGED


@pytest.mark.parametrize("sender", [":1.5", BUS, None])
def test_any_program_tells_its_properties(sender: str | None) -> None:
    assert signal(sender, PROPERTIES, "PropertiesChanged") is Signal.PROPERTIES_CHANGED


@pytest.mark.parametrize(
    ("sender", "interface", "member"),
    [
        (":1.5", BUS, "NameOwnerChanged"),
        (BUS, "org.example.Other", "NameOwnerChanged"),
        (BUS, BUS, "NameAcquired"),
        (":1.5", "org.example.Other", "PropertiesChanged"),
        (":1.5", PROPERTIES, "Get"),
        (None, None, None),
    ],
)
def test_another_signal_tells_nothing(sender: str | None, interface: str | None, member: str | None) -> None:
    assert signal(sender, interface, member) is Signal.OTHER


def test_the_members_followed_among_those_that_changed_are_told() -> None:
    assert followed_members((STATUS, VOLUME), "org.example.Player", {"Volume", "Rate"}) == ("Volume",)


def test_a_change_of_another_interface_is_not_followed() -> None:
    assert followed_members((STATUS,), "org.example.Other", {"Status"}) == ()


def test_a_member_followed_twice_is_told_once() -> None:
    assert followed_members((STATUS, VOLUME, STATUS), "org.example.Player", {"Status", "Volume"}) == (
        "Status",
        "Volume",
    )
