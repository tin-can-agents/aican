from typing import Final

NEUTRAL: Final = "neutral"
NEUTRAL_QUESTION: Final = "neutral_question"
QUESTION_MARKS: Final = frozenset({"?", "\N{FULLWIDTH QUESTION MARK}", "\N{ARABIC QUESTION MARK}"})


def fallback(words: str) -> str:
    return NEUTRAL_QUESTION if words.rstrip()[-1:] in QUESTION_MARKS else NEUTRAL
