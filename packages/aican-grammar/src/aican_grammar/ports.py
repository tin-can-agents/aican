from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_grammar.vocabulary import Intent, Vocabulary


class Recognizer(Protocol):
    @property
    def sentences(self) -> tuple[str, ...]: ...
    def __call__(self, text: str, /) -> Intent | None: ...


class Grammar(Protocol):
    def built(self, vocabulary: Vocabulary, /) -> Recognizer: ...


@runtime_checkable
class GrammarAdapter(Adapter[Grammar], Protocol):
    pass
