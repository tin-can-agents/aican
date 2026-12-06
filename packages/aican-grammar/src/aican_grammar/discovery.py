from importlib.metadata import entry_points
from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found

from aican_grammar.ports import GrammarAdapter

GROUP: Final = "aican.grammars"


def grammar_adapter(name: str, /) -> GrammarAdapter | Unknown | Unfit:
    return found(entry_points(group=GROUP), name, GrammarAdapter)


def grammar_names() -> tuple[str, ...]:
    return tuple(sorted(entry_points(group=GROUP).names))
