from aican_grammar.discovery import GROUP, grammar_adapter, grammar_names
from aican_kernel.discovery import Unknown


def test_the_grammars_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.grammars"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(grammar_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(grammar_names()) == sorted(grammar_names())
