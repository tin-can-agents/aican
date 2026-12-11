from aican_kernel.launches import no_variables, unless_set


def test_a_launch_may_set_no_variable() -> None:
    assert no_variables({"HOME": "/home/someone"}) == {}


def test_a_variable_not_set_is_set() -> None:
    assert unless_set({"QUIET": "1"}, {"HOME": "/home/someone"}) == {"QUIET": "1"}


def test_a_variable_already_set_is_left_alone() -> None:
    assert unless_set({"QUIET": "1"}, {"QUIET": "0"}) == {}
