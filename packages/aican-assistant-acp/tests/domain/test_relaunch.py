from aican_assistant_acp.domain.relaunch import GiveUp, Relaunch, after_a_death


def test_a_first_death_relaunches_the_agent_after_the_pause() -> None:
    assert after_a_death(1, relaunches=2, pause=0.5) == Relaunch(after=0.5)


def test_the_last_relaunch_allowed_is_made() -> None:
    assert after_a_death(2, relaunches=2, pause=0.5) == Relaunch(after=0.5)


def test_a_death_past_the_relaunches_gives_up() -> None:
    assert after_a_death(3, relaunches=2, pause=0.5) == GiveUp(deaths=3)


def test_no_relaunch_allowed_gives_up_at_the_first_death() -> None:
    assert after_a_death(1, relaunches=0, pause=0.5) == GiveUp(deaths=1)
