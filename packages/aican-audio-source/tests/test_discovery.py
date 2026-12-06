from aican_audio_source.discovery import GROUP, audio_source_adapter, audio_source_names
from aican_kernel.discovery import Unknown


def test_the_audio_sources_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.audio_sources"


def test_an_audio_source_no_package_registers_is_unknown() -> None:
    assert isinstance(audio_source_adapter("no-such-audio-source"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(audio_source_names()) == sorted(audio_source_names())
