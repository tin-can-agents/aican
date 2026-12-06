from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_echo_filter.ports import EchoFilterAdapter

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_echo_filter.ports import EchoFilter
    from aican_kernel.adapter import Section

BRICK: Final = "echo_filter"
SENTENCE: Final = "the sentence the bridge said"


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, EchoFilterAdapter) else ["the adapter does not fill the port"]


def taken_for_an_echo(echo_filter: EchoFilter, words: str) -> list[str]:
    return [f"{words!r} is taken for an echo, though it was never said"] if echo_filter.echoes(words) else []


class EchoFilterConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, echo_filter_adapter: EchoFilterAdapter) -> None:
        nothing_wrong(unfilled(echo_filter_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, echo_filter_adapter: EchoFilterAdapter) -> None:
        nothing_wrong(undescribed(echo_filter_adapter))

    def test_the_settings_given_raise_no_problem(
        self, echo_filter_adapter: EchoFilterAdapter, echo_filter_section: Section
    ) -> None:
        nothing_wrong(problems(echo_filter_adapter, echo_filter_section))

    async def test_nothing_is_an_echo_before_anything_was_said(
        self, echo_filter_adapter: EchoFilterAdapter, echo_filter_section: Section
    ) -> None:
        async with echo_filter_adapter.opened(echo_filter_section, context(BRICK)) as echo_filter:
            nothing_wrong(taken_for_an_echo(echo_filter, SENTENCE))

    async def test_two_filters_of_one_adapter_share_nothing_said(
        self, echo_filter_adapter: EchoFilterAdapter, echo_filter_section: Section
    ) -> None:
        async with (
            echo_filter_adapter.opened(echo_filter_section, context(BRICK)) as first,
            echo_filter_adapter.opened(echo_filter_section, context(BRICK)) as second,
        ):
            first.said(SENTENCE, context(BRICK).clock())
            nothing_wrong(taken_for_an_echo(second, SENTENCE))
