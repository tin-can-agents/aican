from aican_acknowledgement.discovery import GROUP, acknowledgement_adapter, acknowledgement_names
from aican_kernel.discovery import Unknown


def test_the_acknowledgements_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.acknowledgements"


def test_an_acknowledgement_no_package_registers_is_unknown() -> None:
    assert isinstance(acknowledgement_adapter("no-such-acknowledgement"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(acknowledgement_names()) == sorted(acknowledgement_names())
