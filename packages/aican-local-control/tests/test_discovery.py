from aican_kernel.discovery import Unknown
from aican_local_control.discovery import GROUP, local_control_adapter, local_control_names


def test_the_local_controls_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.local_controls"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(local_control_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(local_control_names()) == sorted(local_control_names())
