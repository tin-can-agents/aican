from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_grammar.vocabulary import Named

type Word = tuple[str, str, dict[str, str]]


def _word(text: str, meant: str, domain: str) -> Word:
    return text, meant, {"domain": domain}


def names(named: tuple[Named, ...]) -> tuple[Word, ...]:
    return tuple(_word(each.alias, each.alias, domain) for each in named for domain in each.domains)


def channel_words(channels: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]) -> tuple[Word, ...]:
    every = tuple(dict.fromkeys(domains.values()))
    return tuple(
        _word(word, channel, domain) for channel, words in channels.items() for word in words for domain in every
    )
