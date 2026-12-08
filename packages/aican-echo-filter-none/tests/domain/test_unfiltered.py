from aican_echo_filter_none.domain.unfiltered import Unfiltered


def test_words_said_by_the_bridge_are_never_taken_for_its_own() -> None:
    unfiltered = Unfiltered()
    unfiltered.said("go on", 1.0)
    assert not unfiltered.echoes("go on")
