from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import home_assistant_intents
from aican_grammar.vocabulary import Intent
from hassil import Intents, recognize_best
from hassil.intents import SlotList, TextSlotList

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_grammar.vocabulary import Named, Vocabulary

NAME: Final = "name"
CHANNEL: Final = "channel"
OWN: Final = "aican"
EMPTY_LISTS: Final = ("area", "floor")
AREA: Final = "area"
HERE: Final = {AREA: OWN}


@dataclass(frozen=True, slots=True, kw_only=True)
class HassilGrammar:
    intents: Intents
    slot_lists: dict[str, SlotList]

    def __call__(self, text: str, /) -> Intent | None:
        result = recognize_best(
            text, self.intents, slot_lists=self.slot_lists, intent_context=HERE, best_metadata_key=OWN
        )
        if result is None:
            return None
        values = {name: cast("object", entity.value) for name, entity in result.entities.items()}
        slots = tuple((name, float(value)) for name, value in values.items() if isinstance(value, int | float))
        tool, channel = values.get(NAME), values.get(CHANNEL)
        return Intent(
            name=result.intent.name,
            tool=None if tool is None else str(tool),
            channel=None if channel is None else str(channel),
            slots=slots,
        )


def _context(intent: str, domains: Mapping[str, str]) -> dict[str, object]:
    domain = domains.get(intent)
    return {} if domain is None else {"requires_context": {"domain": [domain]}}


def _own(sentences: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]) -> dict[str, list[object]]:
    return {
        intent: [{"sentences": list(each), **_context(intent, domains), "metadata": {OWN: True}}]
        for intent, each in sentences.items()
        if each
    }


def _data_of(kept: Mapping[str, object], intent: str) -> list[object]:
    return cast("dict[str, list[object]]", kept.get(intent, {"data": []}))["data"]


def _merged(kept: Mapping[str, object], own: Mapping[str, list[object]]) -> dict[str, object]:
    return {
        intent: {"data": [*_data_of(kept, intent), *own.get(intent, [])]} for intent in dict.fromkeys([*kept, *own])
    }


def _channels(channels: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]) -> TextSlotList:
    every = tuple(dict.fromkeys(domains.values()))
    return TextSlotList.from_tuples(
        (
            (word, channel, {"domain": domain})
            for channel, words in channels.items()
            for word in words
            for domain in every
        ),
        allow_template=False,
        name=CHANNEL,
    )


def _names(named: tuple[Named, ...]) -> TextSlotList:
    return TextSlotList.from_tuples(
        ((each.alias, each.alias, {"domain": domain}) for each in named for domain in each.domains),
        allow_template=False,
        name=NAME,
    )


def hassil_grammar(vocabulary: Vocabulary) -> HassilGrammar:
    language, domains = vocabulary.language, vocabulary.domains
    shared = cast("dict[str, object]", home_assistant_intents.get_intents(language) or {"intents": {}})
    published = cast("dict[str, object]", shared["intents"])
    kept = {intent: data for intent, data in published.items() if intent in domains}
    intents = _merged(kept, _own(vocabulary.sentences, domains))
    data = {**shared, "language": language, "intents": intents}
    empty = {name: TextSlotList(name=name, values=[]) for name in EMPTY_LISTS}
    lists: dict[str, SlotList] = {
        **empty,
        NAME: _names(vocabulary.names),
        CHANNEL: _channels(vocabulary.channels, domains),
    }
    return HassilGrammar(intents=Intents.from_dict(data), slot_lists=lists)


class Hassil:
    def built(self, vocabulary: Vocabulary, /) -> HassilGrammar:
        return hassil_grammar(vocabulary)


def opened_grammar() -> Hassil:
    return Hassil()
