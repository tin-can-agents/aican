from aican_assistant_acp.implementation.acp.stop import Stop


def stopped() -> Stop:
    stop = Stop()
    stop.hoist()
    return stop


def test_a_stop_is_not_hoisted_at_first() -> None:
    assert not Stop().stopped


def test_a_hoisted_stop_refuses() -> None:
    assert stopped().stopped


def test_lowering_a_hoisted_stop_says_it_was_hoisted() -> None:
    assert stopped().lower()


def test_lowering_a_stop_never_hoisted_says_so() -> None:
    assert not Stop().lower()


def test_a_lowered_stop_no_longer_refuses() -> None:
    stop = stopped()
    _ = stop.lower()
    assert not stop.stopped


def test_hoisting_a_stop_tells_its_listeners() -> None:
    heard: list[str] = []
    stop = Stop()
    stop.listeners.append(lambda: heard.append("stopped"))
    stop.hoist()
    assert heard == ["stopped"]
