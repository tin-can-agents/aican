from aican_kernel.discovery import Unknown
from aican_speech.discovery import GROUP, speech_adapter, speech_names


def test_the_speeches_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.speeches"


def test_a_speech_no_package_registers_is_unknown() -> None:
    assert isinstance(speech_adapter("no-such-speech"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(speech_names()) == sorted(speech_names())
