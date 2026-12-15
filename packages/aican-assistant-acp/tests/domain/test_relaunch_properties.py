from typing import Final

from aican_assistant_acp.domain.relaunch import Relaunch, after_a_death
from hypothesis import given
from hypothesis import strategies as st

COUNTS: Final = st.integers(min_value=0, max_value=1000)
PAUSES: Final = st.floats(min_value=0, max_value=60)


@given(deaths=COUNTS, relaunches=COUNTS, pause=PAUSES)
def test_the_agent_is_relaunched_exactly_while_relaunches_remain(deaths: int, relaunches: int, pause: float) -> None:
    assert isinstance(after_a_death(deaths, relaunches=relaunches, pause=pause), Relaunch) == (deaths <= relaunches)
