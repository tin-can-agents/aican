from aican_acknowledgement_router.settings import Handed, RouterSettings


def test_the_router_has_no_setting_of_its_own() -> None:
    assert not RouterSettings.model_fields


def test_it_reads_the_sentences_of_the_language_among_what_it_is_handed() -> None:
    handed = Handed.model_validate({"sentences": {"neutral": ["Fine."]}, "prompt": "Acknowledge."})
    assert handed.sentences == {"neutral": ["Fine."]}
