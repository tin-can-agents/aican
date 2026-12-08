from typing import Final

from aican_assistant_acp.domain.reopening import Fresh, reopening
from hypothesis import given
from hypothesis import strategies as st

ABILITIES: Final = st.tuples(st.booleans(), st.booleans())


@given(saved=st.text(min_size=1), abilities=ABILITIES)
def test_a_saved_session_is_reopened_whenever_the_agent_can(saved: str, abilities: tuple[bool, bool]) -> None:
    resumes, loads = abilities
    assert isinstance(reopening(saved, resumes=resumes, loads=loads), Fresh) == (not resumes and not loads)


@given(abilities=ABILITIES)
def test_nothing_saved_always_starts_anew(abilities: tuple[bool, bool]) -> None:
    resumes, loads = abilities
    assert reopening(None, resumes=resumes, loads=loads) == Fresh()
