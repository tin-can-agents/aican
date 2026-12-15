from dataclasses import dataclass
from typing import Final

from aican.features.speaking.abilities.announce.domain.confirmations import Confirmations, every_confirmation

NONE_AT_WORK: Final = 0
FIRST_COUNTED: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Wording:
    none_at_work: str
    at_work: tuple[str, ...]
    many_at_work: str
    voice_lost: str
    voice_starting: str
    voice_failed: str
    transport_changed: str
    transport_failed: str
    agent_failed: str
    confirmations: Confirmations


def sentence_for(wording: Wording, at_work: int) -> str | None:
    if at_work == NONE_AT_WORK:
        return wording.none_at_work
    if at_work < FIRST_COUNTED:
        return None
    rank = at_work - FIRST_COUNTED
    return wording.at_work[rank] if rank < len(wording.at_work) else wording.many_at_work


def every_sentence(wording: Wording) -> tuple[str, ...]:
    return (
        wording.none_at_work,
        *wording.at_work,
        wording.many_at_work,
        wording.voice_lost,
        wording.voice_starting,
        wording.voice_failed,
        wording.transport_changed,
        wording.transport_failed,
        wording.agent_failed,
        *every_confirmation(wording.confirmations),
    )
