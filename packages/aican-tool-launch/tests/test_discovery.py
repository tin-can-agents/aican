from aican_kernel.discovery import Unknown
from aican_tool_launch.discovery import GROUP, tool_launch_adapter, tool_launch_names


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.tool_launches"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(tool_launch_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(tool_launch_names()) == sorted(tool_launch_names())
