import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio
from aican_acknowledgement.ports import Outcome, Refused

from aican_acknowledgement_claude_code.domain.phrasing import skipped

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican_acknowledgement.ports import Acknowledgement, Clip, Request, Review, Tell
    from anyio.abc import TaskGroup

logger = logging.getLogger(__name__)

PHRASED: Final = "phrased"
ROUTED: Final = "routed"


@dataclass(slots=True)
class _Speculation:
    done: anyio.Event
    clip: Clip | None = None
    reason: str | None = None
    phrasing: float | None = None
    voicing: float | None = None


@dataclass(slots=True, kw_only=True)
class Phrased:
    phrase: Callable[[str], Awaitable[str | None]]
    voice: Callable[[str], Awaitable[bytes | None]]
    review: Review
    routed: frozenset[str]
    wait: float
    clock: Callable[[], float]
    tasks: TaskGroup
    tell: Tell
    fallback: Acknowledgement | None
    speculations: dict[str, _Speculation] = field(default_factory=dict)
    last: str | None = None
    closed: bool = False

    def _skipped(self, request: Request) -> str | None:
        return skipped(closed=self.closed, route=request.route, routed=self.routed)

    def anticipate(self, request: Request, /) -> None:
        if request.words in self.speculations or self._skipped(request) is not None:
            return
        speculation = _Speculation(done=anyio.Event())
        self.speculations[request.words] = speculation
        _ = self.tasks.start_soon(self._written, request.words, speculation)

    def said(self, sentence: str, /) -> None:
        if self.fallback is not None:
            self.fallback.said(sentence)

    async def _voiced(self, sentence: str, speculation: _Speculation) -> None:
        started = self.clock()
        pcm = await self.voice(sentence)
        speculation.voicing = self.clock() - started
        if pcm is None:
            speculation.reason = "unvoiced"
            return
        speculation.clip = (sentence, pcm)

    async def _written(self, words: str, speculation: _Speculation) -> None:
        started = self.clock()
        try:
            text = await self.phrase(words)
            speculation.phrasing = self.clock() - started
            match None if text is None else self.review(text, last=self.last):
                case None:
                    speculation.reason = "no phrase"
                case Refused(reason=reason, phrase=phrase, matched=matched):
                    logger.info("phrase refused as %s (%s): %r", reason, matched, phrase)
                    speculation.reason = reason
                case sentence:
                    await self._voiced(sentence, speculation)
        finally:
            speculation.done.set()

    def _taken(self, request: Request) -> _Speculation:
        self.anticipate(request)
        speculation = self.speculations[request.words]
        self.speculations.clear()
        return speculation

    async def _routed(
        self, request: Request, reason: str, speculation: _Speculation | None, waited: float
    ) -> Clip | None:
        clip = None if self.fallback is None else await self.fallback(request)
        self.tell(
            Outcome(
                words=request.words,
                sentence=None if clip is None else clip[0],
                source=ROUTED,
                reason=reason,
                phrasing=None if speculation is None else speculation.phrasing,
                voicing=None if speculation is None else speculation.voicing,
                waited=waited,
            )
        )
        return clip

    async def __call__(self, request: Request, /) -> Clip | None:
        started = self.clock()
        skipped = self._skipped(request)
        if skipped is not None:
            self.speculations.clear()
            return await self._routed(request, skipped, None, 0.0)
        speculation = self._taken(request)
        with anyio.move_on_after(self.wait):
            await speculation.done.wait()
        waited = self.clock() - started
        if speculation.clip is None:
            return await self._routed(request, speculation.reason or "late", speculation, waited)
        sentence = speculation.clip[0]
        self.last = sentence
        self.said(sentence)
        logger.info("acknowledgement phrased in %.2f s, voiced in %.2f s", speculation.phrasing, speculation.voicing)
        self.tell(
            Outcome(
                words=request.words,
                sentence=sentence,
                source=PHRASED,
                reason=None,
                phrasing=speculation.phrasing,
                voicing=speculation.voicing,
                waited=waited,
            )
        )
        return speculation.clip
