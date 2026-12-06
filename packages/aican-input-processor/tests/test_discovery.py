from aican_input_processor.discovery import GROUP, input_processor_adapter, input_processor_names
from aican_kernel.discovery import Unknown


def test_the_input_processors_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.input_processors"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(input_processor_adapter("no-such-input-processor"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(input_processor_names()) == sorted(input_processor_names())
