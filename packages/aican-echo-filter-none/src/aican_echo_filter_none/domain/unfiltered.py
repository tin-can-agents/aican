from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Unfiltered:
    def said(self, _sentence: str, _at: float, /) -> None:
        return None

    def echoes(self, _words: str, /) -> bool:
        return False
