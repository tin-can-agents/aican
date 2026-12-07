from typing import TYPE_CHECKING, Final

from aican_assistant_claude_code import (
    words_ar,
    words_de,
    words_en,
    words_es,
    words_fr,
    words_hi,
    words_it,
    words_nl,
    words_pt,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

TOOLS_LEFT_AFTER_A_STOP: Final[Mapping[str, str]] = {
    "ar": words_ar.TOOLS_LEFT_AFTER_A_STOP,
    "de": words_de.TOOLS_LEFT_AFTER_A_STOP,
    "en": words_en.TOOLS_LEFT_AFTER_A_STOP,
    "es": words_es.TOOLS_LEFT_AFTER_A_STOP,
    "fr": words_fr.TOOLS_LEFT_AFTER_A_STOP,
    "hi": words_hi.TOOLS_LEFT_AFTER_A_STOP,
    "it": words_it.TOOLS_LEFT_AFTER_A_STOP,
    "nl": words_nl.TOOLS_LEFT_AFTER_A_STOP,
    "pt": words_pt.TOOLS_LEFT_AFTER_A_STOP,
}


def tools_left_after_a_stop(language: str, /) -> str:
    return TOOLS_LEFT_AFTER_A_STOP.get(language, words_en.TOOLS_LEFT_AFTER_A_STOP)
