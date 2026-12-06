from aican_transcriber.transcript import Transcript


def test_a_transcript_keeps_the_words_and_how_sure_the_recognizer_was() -> None:
    transcript = Transcript(text="hello", scores="0.9")
    assert (transcript.text, transcript.scores) == ("hello", "0.9")
