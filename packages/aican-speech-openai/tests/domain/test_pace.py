from aican_speech_openai.domain.pace import METHOD, tempo
from aican_speech_openai.domain.pace import fingerprint as pace_fingerprint


def test_the_natural_pace_adds_no_filter() -> None:
    assert tempo(1.0) == ()


def test_another_pace_is_set_by_atempo() -> None:
    assert tempo(1.2) == (("atempo", "1.2"),)


def test_the_pace_is_named_by_its_method_and_factor() -> None:
    assert pace_fingerprint(1.2) == "atempo 1.2"


def test_the_method_of_the_pace_is_atempo() -> None:
    assert METHOD == "atempo"
