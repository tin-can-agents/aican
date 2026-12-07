import pytest
from aican_kernel.events import Event

from aican.configuration.settings import UnderstandingSettings
from aican.entrypoints.lifecycle import switched
from aican.entrypoints.understanding import Scoring, opened_scores

pytestmark = pytest.mark.anyio


async def unheard(_event: Event, /) -> None:
    return None


async def test_the_encoder_the_settings_name_scores_each_route() -> None:
    opening = opened_scores(UnderstandingSettings(), [["Stop everything."], ["Thank you very much."]], unheard)
    async with switched(opening) as switch:
        scores = Scoring(switch=switch)("Stop everything.")
    assert scores[0] > scores[1]
