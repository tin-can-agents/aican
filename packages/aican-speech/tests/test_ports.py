from aican_speech.ports import SynthesisFailed


def test_a_failed_synthesis_says_which_sentence_and_why() -> None:
    failed = SynthesisFailed(sentence="Hello.", reason="refused")
    assert (failed.sentence, failed.reason) == ("Hello.", "refused")
