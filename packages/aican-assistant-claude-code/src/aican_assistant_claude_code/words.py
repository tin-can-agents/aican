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


SAY_IT: Final[Mapping[str, str]] = {
    "ar": words_ar.SAY_IT,
    "de": words_de.SAY_IT,
    "en": words_en.SAY_IT,
    "es": words_es.SAY_IT,
    "fr": words_fr.SAY_IT,
    "hi": words_hi.SAY_IT,
    "it": words_it.SAY_IT,
    "nl": words_nl.SAY_IT,
    "pt": words_pt.SAY_IT,
}


def say_it(language: str, /) -> str:
    return SAY_IT.get(language, words_en.SAY_IT)


SAY_THE_RESULT: Final[Mapping[str, str]] = {
    "ar": words_ar.SAY_THE_RESULT,
    "de": words_de.SAY_THE_RESULT,
    "en": words_en.SAY_THE_RESULT,
    "es": words_es.SAY_THE_RESULT,
    "fr": words_fr.SAY_THE_RESULT,
    "hi": words_hi.SAY_THE_RESULT,
    "it": words_it.SAY_THE_RESULT,
    "nl": words_nl.SAY_THE_RESULT,
    "pt": words_pt.SAY_THE_RESULT,
}


def say_the_result(language: str, /) -> str:
    return SAY_THE_RESULT.get(language, words_en.SAY_THE_RESULT)
