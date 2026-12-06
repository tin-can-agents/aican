from aican_kernel.discovery import Unknown
from aican_transcriber.discovery import GROUP, transcriber_adapter, transcriber_names


def test_the_transcribers_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.transcribers"


def test_a_transcriber_no_package_registers_is_unknown() -> None:
    assert isinstance(transcriber_adapter("no-such-transcriber"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(transcriber_names()) == sorted(transcriber_names())
