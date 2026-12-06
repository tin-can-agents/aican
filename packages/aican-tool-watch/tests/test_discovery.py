from aican_kernel.discovery import Unknown
from aican_tool_watch.discovery import GROUP, tool_watch_adapter, tool_watch_names


def test_the_tool_watches_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.tool_watches"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(tool_watch_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(tool_watch_names()) == sorted(tool_watch_names())
