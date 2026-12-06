from aican_error_reporter.discovery import GROUP, error_reporter_adapter, error_reporter_names
from aican_kernel.discovery import Unknown


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.error_reporters"


def test_a_name_no_package_registers_is_unknown() -> None:
    assert isinstance(error_reporter_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(error_reporter_names()) == sorted(error_reporter_names())
