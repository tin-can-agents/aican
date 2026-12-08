from typing import Final

METHOD: Final = "atempo"
NATURAL_PACE: Final = 1.0


def tempo(factor: float) -> tuple[tuple[str, str], ...]:
    return () if factor == NATURAL_PACE else ((METHOD, str(factor)),)


def fingerprint(factor: float) -> str:
    return f"{METHOD} {factor}"
