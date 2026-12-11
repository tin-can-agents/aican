import re
from typing import Final

WORD_START: Final = re.compile(r"(.)([A-Z][a-z]+)")
CAMEL: Final = re.compile(r"([a-z0-9])([A-Z])")


def snake_case(member: str) -> str:
    return CAMEL.sub(r"\1_\2", WORD_START.sub(r"\1_\2", member)).lower()
