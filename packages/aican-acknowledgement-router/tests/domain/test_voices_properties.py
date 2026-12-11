from aican_acknowledgement_router.domain.voices import with_voice
from hypothesis import given
from hypothesis import strategies as st

NAMES = st.sampled_from(["first", "second", "third", "fourth"])
VOICES = st.dictionaries(NAMES, st.integers())


@given(VOICES, NAMES, NAMES, st.integers())
def test_only_the_live_voice_and_the_one_prepared_are_kept(
    voices: dict[str, int], live: str, fingerprint: str, pools: int
) -> None:
    assert with_voice(voices, live=live, fingerprint=fingerprint, pools=pools).keys() <= {live, fingerprint}


@given(VOICES, NAMES, NAMES, st.integers())
def test_the_voice_prepared_has_its_new_clips(voices: dict[str, int], live: str, fingerprint: str, pools: int) -> None:
    assert with_voice(voices, live=live, fingerprint=fingerprint, pools=pools)[fingerprint] == pools
