from aican_kernel.discovery import Unknown
from aican_turn_detector.discovery import GROUP, turn_detector_adapter, turn_detector_names


def test_the_turn_detectors_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.turn_detectors"


def test_a_turn_detector_no_package_registers_is_unknown() -> None:
    assert isinstance(turn_detector_adapter("no-such-turn-detector"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(turn_detector_names()) == sorted(turn_detector_names())
