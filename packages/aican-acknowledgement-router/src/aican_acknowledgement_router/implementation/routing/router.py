import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican_acknowledgement_router.domain.candidates import candidates, kind_of
from aican_acknowledgement_router.domain.voices import with_voice

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from aican_acknowledgement.ports import Cache, Clip, Request, Voice

logger = logging.getLogger(__name__)

CACHE = "acknowledgements"

type _Pools = dict[str, dict[str, bytes]]


async def _voiced(cache: Cache, sentences: Sequence[str]) -> dict[str, bytes]:
    clips: dict[str, bytes] = {}
    for sentence in sentences:
        pcm = await cache(sentence)
        if pcm is not None:
            clips[sentence] = pcm
    return clips


@dataclass(slots=True, kw_only=True)
class Router:
    draw: Callable[[Sequence[str]], str]
    sentences: Mapping[str, Sequence[str]]
    voices: dict[str, _Pools] = field(default_factory=dict)
    last: str | None = None

    async def prepare(self, voice: Voice, /, *, live: str) -> None:
        cache = voice.cache(CACHE)
        pools = {kind: await _voiced(cache, sentences) for kind, sentences in self.sentences.items()}
        self.voices = with_voice(self.voices, live=live, fingerprint=voice.fingerprint, pools=pools)
        logger.info("%d acknowledgements ready", sum(len(pool) for pool in pools.values()))
        await cache.prune()

    def anticipate(self, _request: Request, /) -> None:
        pass

    def said(self, sentence: str, /) -> None:
        self.last = sentence

    async def __call__(self, request: Request, /) -> Clip | None:
        pools = self.voices.get(request.voice, {})
        kind = kind_of(request)
        found = candidates(pools, kind, self.last)
        if not found:
            return None
        sentence = self.draw(found)
        self.last = sentence
        return sentence, pools[kind][sentence]
