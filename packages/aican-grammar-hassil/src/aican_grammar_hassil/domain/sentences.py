from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

type Intents = Mapping[str, Mapping[str, Sequence[object]]]

OWN: Final = "aican"
DATA: Final = "data"


def _context(intent: str, domains: Mapping[str, str]) -> dict[str, object]:
    return {"requires_context": {"domain": [domains[intent]]}} if intent in domains else {}


def _own(sentences: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]) -> dict[str, list[object]]:
    return {
        intent: [{"sentences": list(each), **_context(intent, domains), "metadata": {OWN: True}}]
        for intent, each in sentences.items()
        if each
    }


def _published(published: Intents, domains: Mapping[str, str]) -> dict[str, Sequence[object]]:
    return {intent: data[DATA] for intent, data in published.items() if intent in domains}


def intents(
    published: Intents, sentences: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]
) -> dict[str, dict[str, list[object]]]:
    kept, own = _published(published, domains), _own(sentences, domains)
    return {intent: {DATA: [*kept.get(intent, ()), *own.get(intent, ())]} for intent in dict.fromkeys([*kept, *own])}
