from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_recording.audio import RATE, WIDTH
from aican_recording.ports import Sound, Take

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_recording.ports import RecordingAdapter, Takes

TWENTY_MS: Final = bytes(RATE * WIDTH // 50)


async def kept(takes: Takes) -> None:
    for stream in takes.streams:
        await takes.keep(Take(stream=stream, start=1.0, sounds=(Sound(pcm=TWENTY_MS, at=1.0),)))


class RecordingConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, recording_adapter: RecordingAdapter) -> None:
        nothing_wrong(undescribed(recording_adapter))

    def test_the_settings_given_raise_no_problem(
        self, recording_adapter: RecordingAdapter, recording_section: Section
    ) -> None:
        nothing_wrong(problems(recording_adapter, recording_section))

    async def test_a_take_of_each_stream_it_asks_for_is_kept(
        self, recording_adapter: RecordingAdapter, recording_section: Section
    ) -> None:
        async with recording_adapter.opened(recording_section, context("recording", recording_section)) as takes:
            if takes is not None:
                await kept(takes)
