import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, ClassVar, Final, cast

import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Starting, Stopped
from aican_speech.ports import Cache, Synthesis

if TYPE_CHECKING:
    from aican_speech.ports import SpeechAdapter

BRICK: Final = "speech"


class Told:
    def __init__(self) -> None:
        self.events: list[Event] = []

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


def context(told: Told) -> Context:
    return Context(brick=BRICK, clock=time.monotonic, publish=told)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


def undescribed(adapter: SpeechAdapter) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def problems(adapter: SpeechAdapter, section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


def untold(events: list[Event]) -> list[str]:
    wrongs: list[str] = []
    if not events or events[0] != Starting(brick=BRICK):
        wrongs.append("the adapter did not say it was starting first")
    if not events or events[-1] != Stopped(brick=BRICK):
        wrongs.append("the adapter did not say it stopped last")
    return wrongs


def shapeless(speech: object, cache: object) -> list[str]:
    wrongs: list[str] = []
    if not isinstance(speech, Synthesis):
        wrongs.append("the voice is not a Synthesis")
    if not isinstance(cache, Cache):
        wrongs.append("the cache is not a Cache")
    return wrongs


def unnamed(first: str, second: str) -> list[str]:
    wrongs: list[str] = []
    if not first:
        wrongs.append("the fingerprint is empty")
    if first != second:
        wrongs.append("the fingerprint changed between two readings")
    return wrongs


def not_text(attributes: Mapping[str, object]) -> list[str]:
    return [f"the attribute {key} is not text" for key, value in attributes.items() if not isinstance(value, str)]


class SpeechConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, speech_adapter: SpeechAdapter) -> None:
        nothing_wrong(undescribed(speech_adapter))

    def test_the_settings_given_raise_no_problem(self, speech_adapter: SpeechAdapter, speech_section: Section) -> None:
        nothing_wrong(problems(speech_adapter, speech_section))

    async def test_the_adapter_says_it_starts_and_that_it_stops(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        told = Told()
        async with speech_adapter.opened(speech_section, context(told)):
            pass
        nothing_wrong(untold(told.events))

    async def test_the_voice_and_its_cache_have_the_shape_of_the_port(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told())) as speech:
            nothing_wrong(shapeless(speech, speech.cache("conformance")))

    async def test_the_voice_is_named_by_a_fingerprint_that_holds(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told())) as speech:
            nothing_wrong(unnamed(speech.fingerprint, speech.fingerprint))

    async def test_the_voice_describes_itself_in_text(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told())) as speech:
            nothing_wrong(not_text(speech.attributes))
