from aican_kernel.discovery import Unknown
from aican_recording.discovery import GROUP, recording_adapter, recording_names


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.recordings"


def test_a_name_no_package_registers_is_unknown() -> None:
    assert isinstance(recording_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(recording_names()) == sorted(recording_names())
