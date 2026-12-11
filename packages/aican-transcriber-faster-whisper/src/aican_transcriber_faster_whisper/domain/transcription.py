from typing import TYPE_CHECKING, Protocol

from aican_transcriber.transcript import Transcript

if TYPE_CHECKING:
    from collections.abc import Sequence


class Segment(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def no_speech_prob(self) -> float: ...
    @property
    def avg_logprob(self) -> float: ...


def described(segment: Segment) -> str:
    return f"« {segment.text.strip()} » no speech {segment.no_speech_prob:.2f}, confidence {segment.avg_logprob:.2f}"


def transcript(segments: Sequence[Segment]) -> Transcript:
    return Transcript(
        text=" ".join(segment.text.strip() for segment in segments).strip(),
        scores=" | ".join(map(described, segments)) or "no segment",
    )
