from typing import TYPE_CHECKING, ClassVar, Final, cast

import pytest
from aican_transcriber.ports import TranscriberAdapter

from aican_testing import samples
from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_transcriber.transcript import Transcript

BRICK: Final = "speech_recognition"
LANGUAGE: Final = "en"


def _unsure(confidence: object) -> list[str]:
    if confidence is None or (isinstance(confidence, float | int) and not isinstance(confidence, bool)):
        return []
    return ["the confidence of the transcript is neither a number nor nothing"]


def malformed(transcript: Transcript) -> list[str]:
    return [
        f"the {name} of the transcript is not a text"
        for name, value in (("text", cast("object", transcript.text)), ("scores", cast("object", transcript.scores)))
        if not isinstance(value, str)
    ] + _unsure(cast("object", transcript.confidence))


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, TranscriberAdapter) else ["the adapter does not fill the port"]


class TranscriberConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, transcriber_adapter: TranscriberAdapter) -> None:
        nothing_wrong(unfilled(transcriber_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, transcriber_adapter: TranscriberAdapter) -> None:
        nothing_wrong(undescribed(transcriber_adapter))

    def test_the_settings_given_raise_no_problem(
        self, transcriber_adapter: TranscriberAdapter, transcriber_section: Section
    ) -> None:
        nothing_wrong(problems(transcriber_adapter, transcriber_section))

    async def test_a_sound_comes_back_as_a_transcript(
        self, transcriber_adapter: TranscriberAdapter, transcriber_section: Section
    ) -> None:
        async with transcriber_adapter.opened(transcriber_section, context(BRICK, transcriber_section)) as recognizer:
            nothing_wrong(
                malformed(await recognizer.recognize(samples.tone(1.0), rate=samples.RATE, language=LANGUAGE))
            )

    async def test_a_second_of_silence_comes_back_as_a_transcript_too(
        self, transcriber_adapter: TranscriberAdapter, transcriber_section: Section
    ) -> None:
        async with transcriber_adapter.opened(transcriber_section, context(BRICK, transcriber_section)) as recognizer:
            nothing_wrong(
                malformed(await recognizer.recognize(samples.silence(1.0), rate=samples.RATE, language=LANGUAGE))
            )

    async def test_an_adapter_whose_call_is_cut_short_still_closes(
        self, transcriber_adapter: TranscriberAdapter, transcriber_section: Section
    ) -> None:
        await cut_short(
            transcriber_adapter.opened(transcriber_section, context(BRICK, transcriber_section)),
            lambda recognizer: recognizer.recognize(samples.tone(1.0), rate=samples.RATE, language=LANGUAGE),
        )
