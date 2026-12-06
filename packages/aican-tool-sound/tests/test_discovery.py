from aican_kernel.discovery import Unknown
from aican_tool_sound.discovery import GROUP, tool_sound_adapter, tool_sound_names


def test_the_tool_sounds_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.tool_sounds"


def test_a_tool_sound_no_package_registers_is_unknown() -> None:
    assert isinstance(tool_sound_adapter("no-such-tool-sound"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(tool_sound_names()) == sorted(tool_sound_names())
