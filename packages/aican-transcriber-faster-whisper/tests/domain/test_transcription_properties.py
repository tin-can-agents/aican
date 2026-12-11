from dataclasses import dataclass

from aican_transcriber_faster_whisper.domain.transcription import transcript
from hypothesis import given
from hypothesis import strategies as st


@dataclass(frozen=True)
class FakeSegment:
    text: str
    no_speech_prob: float
    avg_logprob: float


segments = st.lists(
    st.builds(
        FakeSegment,
        text=st.text(),
        no_speech_prob=st.floats(min_value=0.0, max_value=1.0),
        avg_logprob=st.floats(min_value=-10.0, max_value=0.0),
    )
)


@given(segments)
def test_every_word_heard_is_kept_in_order(heard: list[FakeSegment]) -> None:
    assert transcript(heard).text.split() == " ".join(segment.text for segment in heard).split()


@given(segments)
def test_no_space_surrounds_the_text(heard: list[FakeSegment]) -> None:
    text = transcript(heard).text
    assert text == text.strip()


ROUNDING = 1e-9


def within(confidence: float | None, heard: list[FakeSegment]) -> bool:
    confidences = [segment.avg_logprob for segment in heard]
    return confidence is not None and min(confidences) - ROUNDING <= confidence <= max(confidences) + ROUNDING


@given(segments.filter(bool))
def test_the_confidence_lies_between_the_least_and_the_most_sure_segment(heard: list[FakeSegment]) -> None:
    assert within(transcript(heard).confidence, heard)
