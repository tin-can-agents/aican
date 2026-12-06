from aican_kernel.discovery import Unknown
from aican_transport.discovery import GROUP, transport_adapter, transport_names


def test_the_transports_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.transports"


def test_a_transport_no_package_registers_is_unknown() -> None:
    assert isinstance(transport_adapter("no-such-transport"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(transport_names()) == sorted(transport_names())
