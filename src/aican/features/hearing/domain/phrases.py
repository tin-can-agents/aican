from aican.features.hearing.domain.noise import normalized


def _compared(text: str) -> str:
    return normalized(text.replace("\u2019", "'"))


def is_said(text: str, phrases: frozenset[str]) -> bool:
    return _compared(text) in {_compared(each) for each in phrases}
