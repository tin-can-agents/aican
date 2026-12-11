from aican.configuration.language import language_pack
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.features.speaking.domain.text_stages import through


def test_the_stages_after_the_agent_drop_the_opening_acknowledgement_of_the_language() -> None:
    assert through(reply_stages(language_pack("en")), "Got it, but the tests fail.").text == "The tests fail."
