from dataclasses import dataclass

from aican_transcriber.transcript import Transcript
from aican_transcriber_faster_whisper.domain.transcription import transcript


@dataclass(frozen=True)
class FakeSegment:
    text: str
    no_speech_prob: float
    avg_logprob: float


HEARD = (FakeSegment(" Hello", 0.1, -0.2), FakeSegment(" Marc. ", 0.05, -0.3))


def test_the_text_of_every_segment_is_joined() -> None:
    assert transcript(HEARD).text == "Hello Marc."


def test_a_segment_of_spaces_leaves_none_at_the_end() -> None:
    assert transcript((HEARD[0], FakeSegment("  ", 0.9, -1.0))).text == "Hello"


def test_the_scores_of_each_segment_are_described() -> None:
    assert transcript(HEARD).scores == (
        "« Hello » no speech 0.10, confidence -0.20 | « Marc. » no speech 0.05, confidence -0.30"
    )


def test_no_segment_is_said_plainly() -> None:
    assert transcript(()) == Transcript(text="", scores="no segment", confidence=None)


def test_the_confidence_is_the_mean_of_the_segments() -> None:
    assert transcript(HEARD).confidence == -0.25
