from dataclasses import dataclass
from typing import Final

COMPRESSOR: Final = "acompressor"
PCM_FORMAT: Final = ("aformat", "sample_fmts=s16")


def linear(decibels: float) -> float:
    return 10 ** (decibels / 20)


@dataclass(frozen=True, slots=True, kw_only=True)
class Compression:
    threshold: float
    ratio: float
    attack: float
    release: float
    makeup: float

    @property
    def fingerprint(self) -> str:
        return f"{COMPRESSOR} {self.threshold} {self.ratio} {self.attack} {self.release} {self.makeup}"

    @property
    def arguments(self) -> str:
        return (
            f"threshold={linear(self.threshold)}:ratio={self.ratio}:attack={self.attack}"
            f":release={self.release}:makeup={linear(self.makeup)}"
        )


def compression(*, enabled: bool, levels: Compression) -> Compression | None:
    return levels if enabled else None


def compressing(compression: Compression | None) -> tuple[tuple[str, str], ...]:
    return () if compression is None else ((COMPRESSOR, compression.arguments), PCM_FORMAT)


def fingerprint(compression: Compression | None) -> str:
    return "" if compression is None else f" {compression.fingerprint}"
