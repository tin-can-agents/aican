from aican_assistant_acp.domain.reopening import Fresh, Load, Resume, reopening


def test_without_a_saved_session_a_new_one_starts() -> None:
    assert reopening(None, resumes=True, loads=True) == Fresh()


def test_an_empty_saved_session_starts_a_new_one() -> None:
    assert reopening("", resumes=True, loads=True) == Fresh()


def test_a_saved_session_is_resumed_when_the_agent_resumes() -> None:
    assert reopening("s1", resumes=True, loads=True) == Resume(session_id="s1")


def test_a_saved_session_is_loaded_when_the_agent_only_loads() -> None:
    assert reopening("s1", resumes=False, loads=True) == Load(session_id="s1")


def test_a_saved_session_starts_a_new_one_when_the_agent_can_reload_none() -> None:
    assert reopening("s1", resumes=False, loads=False) == Fresh()
