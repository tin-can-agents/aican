from aican_tool_call_dbus.domain.failures import NOT_RUNNING, reason_of
from hypothesis import given
from hypothesis import strategies as st


@given(st.text().filter(lambda error: error not in NOT_RUNNING), st.text())
def test_every_error_of_an_application_is_said_as_it_came(error: str, text: str) -> None:
    assert reason_of(error, text) == f"{error}: {text}"
