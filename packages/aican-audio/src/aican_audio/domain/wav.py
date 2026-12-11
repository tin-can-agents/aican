from dataclasses import dataclass
from typing import Final, Literal

type SampleType = Literal["uint8", "int16", "int32"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Encoding:
    sample_type: SampleType
    center: float
    full_scale: float


@dataclass(frozen=True, slots=True, kw_only=True)
class UnsupportedWidth:
    width: int


ENCODINGS: Final = {
    1: Encoding(sample_type="uint8", center=128.0, full_scale=128.0),
    2: Encoding(sample_type="int16", center=0.0, full_scale=32768.0),
    4: Encoding(sample_type="int32", center=0.0, full_scale=2147483648.0),
}


def encoding_of(width: int) -> Encoding | UnsupportedWidth:
    return ENCODINGS.get(width, UnsupportedWidth(width=width))
