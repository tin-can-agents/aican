from aican_speech_openai.domain.clips import CLIP_NAME, clip_name, stale
from hypothesis import given
from hypothesis import strategies as st

DIGESTS = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
NAMES = st.lists(st.one_of(DIGESTS.map(clip_name), st.text()))


@given(NAMES, st.frozensets(DIGESTS.map(clip_name)))
def test_the_stale_clips_are_clips_given_and_never_asked_for(names: list[str], asked: frozenset[str]) -> None:
    found = stale(names, asked)
    assert set(found) <= set(names) - asked
    assert all(CLIP_NAME.fullmatch(name) for name in found)


@given(DIGESTS)
def test_every_digest_names_a_clip(digest: str) -> None:
    assert CLIP_NAME.fullmatch(clip_name(digest))
