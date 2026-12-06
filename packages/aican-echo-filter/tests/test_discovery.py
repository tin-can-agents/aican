from aican_echo_filter.discovery import GROUP, echo_filter_adapter, echo_filter_names
from aican_kernel.discovery import Unknown


def test_the_echo_filters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.echo_filters"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(echo_filter_adapter("no-such-echo-filter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(echo_filter_names()) == sorted(echo_filter_names())
