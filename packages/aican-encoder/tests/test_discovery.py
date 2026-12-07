from aican_encoder.discovery import GROUP, encoder_adapter, encoder_names
from aican_kernel.discovery import Unknown


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.encoders"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(encoder_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(encoder_names()) == sorted(encoder_names())
