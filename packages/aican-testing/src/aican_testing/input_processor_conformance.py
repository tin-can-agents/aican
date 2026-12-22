from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_input_processor.ports import InputProcessorAdapter

from aican_testing import samples
from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_input_processor.ports import InputProcessor
    from aican_kernel.adapter import Section

BRICK: Final = "input_processing"


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, InputProcessorAdapter) else ["the adapter does not fill the port"]


def inconsistent(processor: InputProcessor | None) -> list[str]:
    if processor is None:
        return []
    return [*_lead(processor), *_length(processor), *_estimate(processor)]


def _lead(processor: InputProcessor) -> list[str]:
    return [] if processor.lead >= 0.0 else ["lead is a negative duration"]


def _length(processor: InputProcessor) -> list[str]:
    heard = samples.tone(0.02)
    processed = processor(heard, samples.silence(0.02))
    return [] if len(processed) == len(heard) else ["what is processed is not as long as what was heard"]


def _estimate(processor: InputProcessor) -> list[str]:
    if processor.estimator is None:
        return []
    estimate = processor.estimator(samples.silence(0.1), samples.silence(0.2))
    return [] if estimate is None or estimate.delay >= 0.0 else ["the delay estimated is negative"]


class InputProcessorConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, input_processor_adapter: InputProcessorAdapter) -> None:
        nothing_wrong(unfilled(input_processor_adapter))

    def test_every_setting_of_the_adapter_has_a_description(
        self, input_processor_adapter: InputProcessorAdapter
    ) -> None:
        nothing_wrong(undescribed(input_processor_adapter))

    def test_the_settings_given_raise_no_problem(
        self, input_processor_adapter: InputProcessorAdapter, input_processor_section: Section
    ) -> None:
        nothing_wrong(problems(input_processor_adapter, input_processor_section))

    async def test_what_is_processed_is_as_long_as_what_was_heard(
        self, input_processor_adapter: InputProcessorAdapter, input_processor_section: Section
    ) -> None:
        async with input_processor_adapter.opened(
            input_processor_section, context(BRICK, input_processor_section)
        ) as processor:
            nothing_wrong(inconsistent(processor))
