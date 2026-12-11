from aican.features.control.abilities.serve_tools.domain.answer import Answer, answer_of, failure
from aican.features.control.domain.ports import Done, Failed


def test_an_outcome_without_a_value_is_done() -> None:
    assert answer_of(Done(value=None)) == Answer(text="done", failed=False)


def test_a_value_is_answered_as_json() -> None:
    assert answer_of(Done(value={"volume": 0.5})) == Answer(text='{"volume": 0.5}', failed=False)


def test_a_failure_answers_its_reason() -> None:
    assert answer_of(Failed(reason="not running")) == Answer(text="not running", failed=True)


def test_a_refusal_before_any_call_is_a_failure() -> None:
    assert failure("no such command") == Answer(text="no such command", failed=True)
