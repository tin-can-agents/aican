from aican_effect.discovery import GROUP, effect_adapter, effect_names
from aican_kernel.discovery import Unknown


def test_the_effects_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.effects"


def test_an_adapter_no_package_registers_is_unknown() -> None:
    assert isinstance(effect_adapter("no-such-effect"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(effect_names()) == sorted(effect_names())
