from aican_tool_watch_dbus.domain.rules import match_rules

OWNER = "sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',member='NameOwnerChanged'"
CHANGE = "interface='org.freedesktop.DBus.Properties',member='PropertiesChanged'"


def test_a_destination_is_followed_by_its_owner() -> None:
    assert match_rules(("a.b",), ()) == (f"type='signal',{OWNER},arg0namespace='a.b'",)


def test_an_interface_is_followed_by_its_properties() -> None:
    assert match_rules((), ("a.b",)) == (f"type='signal',{CHANGE},arg0='a.b'",)


def test_an_interface_named_twice_is_followed_once() -> None:
    assert match_rules((), ("a.b", "c.d", "a.b")) == match_rules((), ("a.b", "c.d"))


def test_the_owners_come_before_the_properties() -> None:
    assert match_rules(("a.b",), ("c.d",)) == (*match_rules(("a.b",), ()), *match_rules((), ("c.d",)))
