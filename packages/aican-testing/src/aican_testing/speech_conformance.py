import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Final, cast, override

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Failed, Ready
from aican_speech.ports import Cache, Synthesis, SynthesisFailed

from aican_testing.conformance import cut_short

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican_speech.ports import SpeechAdapter

BRICK: Final = "speech"
SENTENCE: Final = "Can you hear me?"
PATIENCE: Final = 10.0


class Told:
    def __init__(self) -> None:
        self.events: list[Event] = []

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


class Verdict(Told):
    def __init__(self) -> None:
        super().__init__()
        self.given: anyio.Event = anyio.Event()

    @override
    async def __call__(self, event: Event, /) -> None:
        await super().__call__(event)
        if isinstance(event, Ready | Failed):
            self.given.set()


@dataclass(frozen=True, slots=True, kw_only=True)
class Outage:
    adapter: SpeechAdapter
    section: Section
    begins: Callable[[], None]
    ends: Callable[[], None]


class Recovery(Told):
    def __init__(self) -> None:
        super().__init__()
        self._changed: anyio.Event = anyio.Event()

    @override
    async def __call__(self, event: Event, /) -> None:
        await super().__call__(event)
        changed, self._changed = self._changed, anyio.Event()
        changed.set()

    def _last(self) -> Event | None:
        return next((event for event in reversed(self.events) if isinstance(event, Ready | Failed)), None)

    async def says(self, verdict: type[Ready | Failed], patience: float) -> bool:
        with anyio.move_on_after(patience):
            while not isinstance(self._last(), verdict):
                await self._changed.wait()
            return True
        return False


async def unrecovered(outage: Outage, patience: float) -> list[str]:
    told = Recovery()
    async with outage.adapter.opened(outage.section, context(told, outage.section)) as speech:
        if not await told.says(Ready, patience):
            return ["the adapter did not say that it is ready with a server that answers"]
        outage.begins()
        _ = await speech.whole(SENTENCE)
        if not await told.says(Failed, patience):
            return ["the adapter did not say that it failed once its server was down"]
        outage.ends()
        if not await told.says(Ready, patience):
            return ["the adapter did not say by itself that it is ready again once its server was back"]
    return []


async def unfounded(speech: Synthesis, events: list[Event]) -> list[str]:
    if not any(isinstance(event, Ready) for event in events):
        return []
    match await speech.whole(SENTENCE):
        case SynthesisFailed(reason=reason):
            return [f"the adapter said it was ready and cannot speak: {reason}"]
        case _:
            return []


async def verdict(told: Verdict, patience: float) -> list[str]:
    with anyio.move_on_after(patience):
        await told.given.wait()
        return []
    return ["the adapter said neither that it is ready nor that it failed"]


def context(told: Told, section: Section) -> Context:
    return Context(brick=BRICK, clock=time.monotonic, publish=told, section=lambda: section)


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

    async def test_the_adapter_is_ready_only_once_it_can_speak(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        told = Verdict()
        async with speech_adapter.opened(speech_section, context(told, speech_section)) as speech:
            nothing_wrong(await verdict(told, PATIENCE))
            nothing_wrong(await unfounded(speech, told.events))

    async def test_an_adapter_whose_server_comes_back_is_ready_again_with_no_request(self, outage: Outage) -> None:
        nothing_wrong(await unrecovered(outage, PATIENCE))

    async def test_the_voice_and_its_cache_have_the_shape_of_the_port(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told(), speech_section)) as speech:
            nothing_wrong(shapeless(speech, speech.cache("conformance")))

    async def test_the_voice_is_named_by_a_fingerprint_that_holds(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told(), speech_section)) as speech:
            nothing_wrong(unnamed(speech.fingerprint, speech.fingerprint))

    async def test_the_voice_describes_itself_in_text(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        async with speech_adapter.opened(speech_section, context(Told(), speech_section)) as speech:
            nothing_wrong(not_text(speech.attributes))

    async def test_an_adapter_whose_call_is_cut_short_still_closes(
        self, speech_adapter: SpeechAdapter, speech_section: Section
    ) -> None:
        await cut_short(
            speech_adapter.opened(speech_section, context(Told(), speech_section)),
            lambda speech: speech.whole(SENTENCE),
        )
