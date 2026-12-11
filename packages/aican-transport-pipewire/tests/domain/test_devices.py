from aican_transport_pipewire.domain.devices import Change, absence, change, pattern, suits


def test_a_node_is_looked_for_by_its_name() -> None:
    assert pattern("speakers") == "^speakers:"


def test_the_signs_of_a_name_are_taken_as_they_are() -> None:
    assert pattern("speakers (left)") == r"^speakers \(left\):"


def test_without_a_name_the_systems_ports_are_looked_for() -> None:
    assert pattern(None) == "^system:"


def test_every_port_of_a_named_node_suits() -> None:
    assert suits("speakers:playback_1", "speakers", "playback")


def test_without_a_name_the_ports_of_the_direction_suit() -> None:
    assert suits("system:playback_1", None, "playback")


def test_without_a_name_the_ports_of_the_other_direction_do_not_suit() -> None:
    assert not suits("system:playback_1", None, "capture")


def test_the_absence_of_a_named_node_names_it() -> None:
    assert absence("speakers") == "no node named speakers"


def test_the_absence_without_a_name_is_that_of_a_default_device() -> None:
    assert absence(None) == "no default device"


def test_a_device_found_at_first_changes_nothing() -> None:
    assert change({}, "capture", found=True) is Change.NONE


def test_a_device_missing_at_first_is_lost() -> None:
    assert change({}, "capture", found=False) is Change.LOST


def test_a_device_still_missing_changes_nothing() -> None:
    assert change({"capture": False}, "capture", found=False) is Change.NONE


def test_a_device_that_was_there_is_lost() -> None:
    assert change({"capture": True}, "capture", found=False) is Change.LOST


def test_the_last_missing_device_found_makes_them_all_found() -> None:
    assert change({"capture": False, "playback": True}, "capture", found=True) is Change.ALL_FOUND


def test_a_device_found_while_the_other_is_missing_changes_nothing() -> None:
    assert change({"capture": False, "playback": False}, "capture", found=True) is Change.NONE
