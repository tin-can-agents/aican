from aican_kernel.launches import no_variables


def test_a_launch_may_set_no_variable() -> None:
    assert no_variables({"HOME": "/home/someone"}) == {}
