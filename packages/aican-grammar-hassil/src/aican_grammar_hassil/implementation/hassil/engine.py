from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import home_assistant_intents
from hassil import Intents, recognize_best
from hassil.intents import SlotList, TextSlotList
from hassil.parse_expression import parse_sentence
from hassil.sample import sample_expression

from aican_grammar_hassil.domain import sentences
from aican_grammar_hassil.domain.intents import CHANNEL, NAME, heard_intent
from aican_grammar_hassil.domain.sentences import OWN
from aican_grammar_hassil.domain.words import Word, channel_words, names

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_grammar.vocabulary import Intent, Vocabulary

AREA: Final = "area"
EMPTY_LISTS: Final = (AREA, "floor")
HERE: Final = {AREA: OWN}


@dataclass(frozen=True, slots=True, kw_only=True)
class HassilGrammar:
    intents: Intents
    slot_lists: dict[str, SlotList]
    sentences: tuple[str, ...]

    def __call__(self, text: str, /) -> Intent | None:
        result = recognize_best(
            text, self.intents, slot_lists=self.slot_lists, intent_context=HERE, best_metadata_key=OWN
        )
        if result is None:
            return None
        values = {name: cast("object", entity.value) for name, entity in result.entities.items()}
        return heard_intent(result.intent.name, values)


def _listed(name: str, words: tuple[Word, ...]) -> TextSlotList:
    return TextSlotList.from_tuples(words, allow_template=False, name=name)


def _spelled_out(sentences: Mapping[str, tuple[str, ...]], lists: dict[str, SlotList]) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            " ".join(text.split())
            for templates in sentences.values()
            for template in templates
            for text in sample_expression(parse_sentence(template).expression, lists)
        )
    )


def hassil_grammar(vocabulary: Vocabulary) -> HassilGrammar:
    language, domains = vocabulary.language, vocabulary.domains
    shared = cast("dict[str, object]", home_assistant_intents.get_intents(language) or {"intents": {}})
    published = cast("sentences.Intents", shared["intents"])
    intents = sentences.intents(published, vocabulary.sentences, domains)
    lists: dict[str, SlotList] = {
        **{name: TextSlotList(name=name, values=[]) for name in EMPTY_LISTS},
        NAME: _listed(NAME, names(vocabulary.names)),
        CHANNEL: _listed(CHANNEL, channel_words(vocabulary.channels, domains)),
    }
    return HassilGrammar(
        intents=Intents.from_dict({**shared, "language": language, "intents": intents}),
        slot_lists=lists,
        sentences=_spelled_out(vocabulary.sentences, lists),
    )


class Hassil:
    def built(self, vocabulary: Vocabulary, /) -> HassilGrammar:
        return hassil_grammar(vocabulary)


def opened_grammar() -> Hassil:
    return Hassil()
