from typing import TYPE_CHECKING

from aican_tool_watch_dbus.domain.signals import BUS, PROPERTIES

if TYPE_CHECKING:
    from collections.abc import Iterable


def _owner_rule(destination: str) -> str:
    return f"type='signal',sender='{BUS}',interface='{BUS}',member='NameOwnerChanged',arg0namespace='{destination}'"


def _change_rule(interface: str) -> str:
    return f"type='signal',interface='{PROPERTIES}',member='PropertiesChanged',arg0='{interface}'"


def match_rules(destinations: Iterable[str], interfaces: Iterable[str]) -> tuple[str, ...]:
    return (*map(_owner_rule, destinations), *map(_change_rule, dict.fromkeys(interfaces)))
