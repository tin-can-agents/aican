from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


def with_voice[P](voices: Mapping[str, P], *, live: str, fingerprint: str, pools: P) -> dict[str, P]:
    return {name: kept for name, kept in voices.items() if name == live} | {fingerprint: pools}
