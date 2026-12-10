from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

SAMPLE_BYTES: Final = 2
PCM_RATE: Final = 24000


def whole_samples(pcm: bytes) -> tuple[bytes, bytes]:
    cut = len(pcm) - len(pcm) % SAMPLE_BYTES
    return pcm[:cut], pcm[cut:]


def rate_of(named: Sequence[str]) -> int:
    return int(named[0]) if named else PCM_RATE
