from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_encoder.ports import EncoderAdapter

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aican_kernel.adapter import Section

BRICK: Final = "understanding"
EXAMPLES: Final = (("Stop everything.",), ("Thank you very much.", "Thanks a lot."))


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, EncoderAdapter) else ["the adapter does not fill the port"]


def misscored(scores: Sequence[float]) -> list[str]:
    if len(scores) != len(EXAMPLES):
        return ["there is not one score per route"]
    return [] if scores[0] > scores[1] else ["an example of a route does not score highest on its own route"]


class EncoderConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, encoder_adapter: EncoderAdapter) -> None:
        nothing_wrong(unfilled(encoder_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, encoder_adapter: EncoderAdapter) -> None:
        nothing_wrong(undescribed(encoder_adapter))

    def test_the_settings_given_raise_no_problem(
        self, encoder_adapter: EncoderAdapter, encoder_section: Section
    ) -> None:
        nothing_wrong(problems(encoder_adapter, encoder_section))

    async def test_each_route_gets_a_score_and_its_own_example_scores_highest_on_it(
        self, encoder_adapter: EncoderAdapter, encoder_section: Section
    ) -> None:
        async with encoder_adapter.opened(encoder_section, context(BRICK, encoder_section)) as encoder:
            nothing_wrong(misscored(encoder.scorer(EXAMPLES)(EXAMPLES[0][0])))
