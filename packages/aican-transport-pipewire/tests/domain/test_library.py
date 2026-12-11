from aican_transport_pipewire.domain.library import is_pipewire, unfit


def test_a_version_that_names_pipewire_is_pipewires() -> None:
    assert is_pipewire("3.1.6 (using PipeWire 1.6.2)")


def test_the_version_of_another_jack_is_not_pipewires() -> None:
    assert not is_pipewire("1.9.21")


def test_no_version_is_not_pipewires() -> None:
    assert not is_pipewire(None)


def test_a_library_that_is_not_there_is_told() -> None:
    assert unfit("libjack.so.0", None) == "libjack.so.0 not found"


def test_the_library_of_another_jack_is_told_with_its_version() -> None:
    assert unfit("libjack.so.0", "1.9.21") == "libjack.so.0 is JACK 1.9.21"
