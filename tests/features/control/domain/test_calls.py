from aican.features.control.domain.calls import environment_for


def test_a_launch_is_told_the_output_its_sound_goes_to() -> None:
    assert environment_for("aican") == {"PULSE_SINK": "aican"}


def test_a_launch_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert environment_for(None) == {}
