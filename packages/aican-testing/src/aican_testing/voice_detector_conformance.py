from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_voice_detector.ports import VoiceDetectorAdapter

from aican_testing import samples
from aican_testing.conformance import context, not_a_probability, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_voice_detector.ports import VoiceDetector

BRICK: Final = "voice_activity"
PACKET: Final = 0.02
HEARD: Final = 25


async def scored(adapter: VoiceDetectorAdapter, section: Section, pcm: bytes, seconds: float) -> list[float]:
    async with adapter.opened(section, context(BRICK, section)) as detector:
        return [detector.probability(chunk, samples.RATE) for chunk in samples.chunks(pcm, seconds)]


def out_of_range(detector: VoiceDetector) -> list[str]:
    return not_a_probability([detector.threshold])


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, VoiceDetectorAdapter) else ["the adapter does not fill the port"]


class VoiceDetectorConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, voice_detector_adapter: VoiceDetectorAdapter) -> None:
        nothing_wrong(unfilled(voice_detector_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, voice_detector_adapter: VoiceDetectorAdapter) -> None:
        nothing_wrong(undescribed(voice_detector_adapter))

    def test_the_settings_given_raise_no_problem(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        nothing_wrong(problems(voice_detector_adapter, voice_detector_section))

    async def test_the_threshold_is_a_probability(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        async with voice_detector_adapter.opened(
            voice_detector_section, context(BRICK, voice_detector_section)
        ) as detector:
            nothing_wrong(out_of_range(detector))

    async def test_what_a_second_of_silence_scores_is_a_probability(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        nothing_wrong(
            not_a_probability(
                await scored(voice_detector_adapter, voice_detector_section, samples.silence(1.0), PACKET)
            )
        )

    async def test_what_a_second_of_a_tone_scores_is_a_probability(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        nothing_wrong(
            not_a_probability(await scored(voice_detector_adapter, voice_detector_section, samples.tone(1.0), PACKET))
        )

    async def test_a_packet_of_ten_milliseconds_scores_a_probability_too(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        nothing_wrong(
            not_a_probability(await scored(voice_detector_adapter, voice_detector_section, samples.tone(1.0), 0.01))
        )

    async def test_two_detectors_opened_from_the_adapter_do_not_share_what_they_heard(
        self, voice_detector_adapter: VoiceDetectorAdapter, voice_detector_section: Section
    ) -> None:
        packets = samples.chunks(samples.tone(1.0), PACKET)[:HEARD]
        async with (
            voice_detector_adapter.opened(voice_detector_section, context(BRICK, voice_detector_section)) as first,
            voice_detector_adapter.opened(voice_detector_section, context(BRICK, voice_detector_section)) as second,
        ):
            _ = [first.probability(packet, samples.RATE) for packet in packets]
            again = [second.probability(packet, samples.RATE) for packet in packets]
        async with voice_detector_adapter.opened(
            voice_detector_section, context(BRICK, voice_detector_section)
        ) as fresh:
            expected = [fresh.probability(packet, samples.RATE) for packet in packets]
        nothing_wrong([] if again == expected else ["a detector remembers what another one heard"])
