from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import anyio
from aican_acknowledgement.discovery import acknowledgement_adapter
from aican_acknowledgement.ports import Bridge, Refused, Request
from aican_acknowledgement.settings import PROMPT, SENTENCES, WARM_UP
from aican_kernel.discovery import Unfit, Unknown

from aican.entrypoints.lifecycle import Cut
from aican.features.conversation.domain.turn_trace import AcknowledgementChosen
from aican.features.speaking.abilities.acknowledge.domain.kinds import NEUTRAL, NEUTRAL_QUESTION, fallback
from aican.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping

    from aican_acknowledgement.ports import (
        Acknowledgement,
        AcknowledgementAdapter,
        Clip,
        Outcome,
        Review,
        Voices,
    )
    from aican_kernel.adapter import Context

    from aican.configuration.language import LanguagePack, PhrasingWording
    from aican.configuration.settings import AcknowledgementSettings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.conversation.domain.turn_trace import Report


def adapter_of(name: str) -> AcknowledgementAdapter:
    match acknowledgement_adapter(name):
        case Unknown() | Unfit():
            message = f"the acknowledgement {name} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: AcknowledgementSettings, language: LanguagePack, name: str) -> Mapping[str, object]:
    own = cast("Mapping[str, object]", settings.tables().get(name, {}))
    sentences = {
        **{route.name: list(route.sentences) for route in language.acknowledgements},
        NEUTRAL: list(language.neutral_acknowledgements),
        NEUTRAL_QUESTION: list(language.neutral_question_acknowledgements),
    }
    wording = language.phrasing
    phrasing = {} if wording is None else {PROMPT: wording.prompt, WARM_UP: wording.warm_up}
    return {**own, SENTENCES: sentences, **phrasing}


def review_of(wording: PhrasingWording | None) -> Review | None:
    if wording is None:
        return None
    rules = PhraseRules(forbidden=wording.forbidden)

    def review(text: str, /, *, last: str | None) -> str | Refused:
        match checked(text, rules, last=last):
            case PhraseRefused(reason=reason, phrase=phrase, matched=matched):
                return Refused(reason=reason, phrase=phrase, matched=matched)
            case sentence:
                return sentence

    return review


def chosen(outcome: Outcome, at: float) -> AcknowledgementChosen:
    return AcknowledgementChosen(
        words=outcome.words,
        sentence=outcome.sentence,
        source=outcome.source,
        reason=outcome.reason,
        phrasing=outcome.phrasing,
        voicing=outcome.voicing,
        waited=outcome.waited,
        at=at,
    )


def bridge_of(voices: Voices, language: LanguagePack, telemetry: Callable[[Report], None]) -> Bridge:
    def tell(outcome: Outcome, /) -> None:
        telemetry(chosen(outcome, anyio.current_time()))

    return Bridge(voices=voices, review=review_of(language.phrasing), tell=tell, fallback=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening:
    settings: AcknowledgementSettings
    language: LanguagePack
    bridge: Bridge
    context: Context

    @asynccontextmanager
    async def _joined(self, name: str, behind: Acknowledgement | None) -> AsyncGenerator[Acknowledgement]:
        section = section_of(self.settings, self.language, name)
        async with (
            adapter_of(name).opened(section, replace(self.context, section=lambda: section)) as joinable,
            joinable.joined(replace(self.bridge, fallback=behind)) as acknowledgement,
        ):
            yield acknowledgement

    @asynccontextmanager
    async def opened(self) -> AsyncGenerator[Acknowledgement]:
        name, behind = self.settings.adapter, self.settings.fallback
        if behind == name:
            async with self._joined(name, None) as alone:
                yield alone
            return
        async with self._joined(behind, None) as fallback_said, self._joined(name, fallback_said) as acknowledgement:
            yield acknowledgement


type Routed = Callable[[str], str | None]


def request_of(words: str, route_of: Routed, voice: str) -> Request:
    return Request(words=words, route=route_of(words), fallback=fallback(words), voice=voice)


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledged:
    switch: Switched[Acknowledgement]
    route_of: Routed
    voice: str

    async def __call__(self, words: str) -> Clip | None:
        request = request_of(words, self.route_of, self.voice)

        async def acknowledged(acknowledgement: Acknowledgement) -> Clip | None:
            return await acknowledgement(request)

        match await self.switch.call(acknowledged):
            case Cut():
                return None
            case clip:
                return clip
