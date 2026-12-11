from aican_transport_pipewire.domain.library import is_pipewire
from aican_transport_pipewire.implementation.jack.library import LIBRARY, jack_version


def test_a_library_that_is_not_there_has_no_version() -> None:
    assert jack_version("libaican-no-such-jack.so.0") is None


def test_the_library_of_pipewire_says_so_in_its_version() -> None:
    assert is_pipewire(jack_version(LIBRARY))
