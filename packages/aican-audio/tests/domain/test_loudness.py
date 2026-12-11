from aican_audio.domain.loudness import integrated_of


def test_the_last_measure_told_is_the_loudness() -> None:
    assert integrated_of(({"lavfi.r128.I": "-30.0"}, {"lavfi.r128.I": "-23.5"}), None) == -23.5


def test_a_frame_that_tells_no_integrated_measure_is_passed_over() -> None:
    assert integrated_of(({"lavfi.r128.I": "-23.5"}, {"lavfi.r128.M": "-20.0"}), None) == -23.5


def test_nothing_told_keeps_the_loudness_measured_before() -> None:
    assert integrated_of(({"lavfi.r128.M": "-20.0"},), -23.5) == -23.5


def test_a_measure_at_the_gate_is_no_loudness() -> None:
    assert integrated_of(({"lavfi.r128.I": "-70.0"},), -23.5) is None


def test_a_measure_just_above_the_gate_is_a_loudness() -> None:
    assert integrated_of(({"lavfi.r128.I": "-69.9"},), None) == -69.9
