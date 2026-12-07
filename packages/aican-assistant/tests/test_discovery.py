from aican_assistant.discovery import GROUP, assistant_adapter, assistant_names
from aican_kernel.discovery import Unknown


def test_the_assistants_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.assistants"


def test_an_assistant_no_package_registers_is_unknown() -> None:
    assert isinstance(assistant_adapter("no-such-assistant"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(assistant_names()) == sorted(assistant_names())
