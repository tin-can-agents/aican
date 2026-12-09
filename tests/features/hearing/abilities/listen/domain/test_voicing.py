from aican.features.hearing.abilities.listen.domain.voicing import Voicing, is_loud, is_probable

VOICING = Voicing(volume_threshold=100.0, probability=0.5)


def test_a_sound_scored_above_the_probability_is_probable_voice() -> None:
    assert is_probable(VOICING, probability=0.9)


def test_a_sound_scored_exactly_at_the_probability_is_probable_voice() -> None:
    assert is_probable(VOICING, probability=0.5)


def test_a_sound_scored_below_the_probability_is_not_probable_voice() -> None:
    assert not is_probable(VOICING, probability=0.49)


def test_a_sound_louder_than_the_volume_threshold_is_loud() -> None:
    assert is_loud(VOICING, volume=500.0)


def test_a_sound_exactly_as_loud_as_the_volume_threshold_is_loud() -> None:
    assert is_loud(VOICING, volume=100.0)


def test_a_sound_quieter_than_the_volume_threshold_is_not_loud() -> None:
    assert not is_loud(VOICING, volume=99.0)
