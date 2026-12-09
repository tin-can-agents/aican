from hypothesis import given
from hypothesis import strategies as st

from aican.features.hearing.abilities.listen.domain.voicing import Voicing, is_loud, is_probable

UNIT = st.floats(min_value=0.0, max_value=1.0)
VOLUMES = st.floats(min_value=0.0, max_value=32768.0)


@given(UNIT, UNIT, VOLUMES)
def test_a_sound_is_probable_voice_when_it_reaches_the_probability_whatever_its_volume(
    threshold: float, probability: float, volume: float
) -> None:
    voicing = Voicing(volume_threshold=volume, probability=threshold)
    assert is_probable(voicing, probability=probability) == (probability >= threshold)


@given(VOLUMES, VOLUMES, UNIT)
def test_a_sound_is_loud_when_it_reaches_the_volume_threshold_whatever_its_score(
    threshold: float, volume: float, probability: float
) -> None:
    voicing = Voicing(volume_threshold=threshold, probability=probability)
    assert is_loud(voicing, volume=volume) == (volume >= threshold)
