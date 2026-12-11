from aican_agent_output.discovery import GROUP, agent_output_adapter, agent_output_names
from aican_kernel.discovery import Unknown


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.agent_outputs"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(agent_output_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(agent_output_names()) == sorted(agent_output_names())
