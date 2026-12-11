from typing import Final

from aican_tool_call_dbus.domain.naming import snake_case
from hypothesis import given
from hypothesis import strategies as st

MEMBERS: Final = st.from_regex(r"[A-Za-z0-9]*", fullmatch=True)


@given(MEMBERS)
def test_a_name_holds_the_letters_of_its_member_in_lower_case(member: str) -> None:
    assert snake_case(member).replace("_", "") == member.lower()


@given(MEMBERS)
def test_a_name_already_in_snake_case_stays_as_it_is(member: str) -> None:
    assert snake_case(snake_case(member)) == snake_case(member)
