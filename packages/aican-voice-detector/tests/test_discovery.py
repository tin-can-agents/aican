from aican_kernel.discovery import Unknown
from aican_voice_detector.discovery import GROUP, voice_detector_adapter, voice_detector_names


def test_the_voice_detectors_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.voice_detectors"


def test_a_voice_detector_no_package_registers_is_unknown() -> None:
    assert isinstance(voice_detector_adapter("no-such-voice-detector"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(voice_detector_names()) == sorted(voice_detector_names())
