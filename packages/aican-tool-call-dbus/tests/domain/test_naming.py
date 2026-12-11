import pytest
from aican_tool_call_dbus.domain.naming import snake_case


@pytest.mark.parametrize(
    ("member", "snake"),
    [
        ("PlayPause", "play_pause"),
        ("CanGoNext", "can_go_next"),
        ("OpenUri", "open_uri"),
        ("Volume", "volume"),
        ("GetURLNow", "get_url_now"),
        ("Mode2Set", "mode2_set"),
    ],
)
def test_a_member_is_named_as_dbus_fast_names_it(member: str, snake: str) -> None:
    assert snake_case(member) == snake
