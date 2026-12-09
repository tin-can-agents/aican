from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_grammar.ports import GrammarAdapter

GROUP: Final = "aican.grammars"


def grammar_adapter(name: str, /) -> GrammarAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, GrammarAdapter)


def grammar_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
