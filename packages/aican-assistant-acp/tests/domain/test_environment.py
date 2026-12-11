from aican_assistant_acp.domain.environment import environment_of


def test_a_variable_named_is_passed_from_the_bridge_s_environment() -> None:
    assert environment_of(("DISPLAY",), {"DISPLAY": ":1", "EDITOR": "vi"}, {}) == {"DISPLAY": ":1"}


def test_a_variable_named_but_absent_from_the_bridge_s_environment_is_not_passed() -> None:
    assert environment_of(("SSH_AUTH_SOCK",), {"DISPLAY": ":1"}, {}) == {}


def test_a_variable_set_in_the_settings_wins_over_the_one_passed() -> None:
    assert environment_of(("DISPLAY",), {"DISPLAY": ":1"}, {"DISPLAY": ":2"}) == {"DISPLAY": ":2"}


def test_the_variables_set_in_the_settings_are_added_to_those_passed() -> None:
    passed = environment_of(("DISPLAY",), {"DISPLAY": ":1"}, {"PROTOCOL": "v1"})
    assert passed == {"DISPLAY": ":1", "PROTOCOL": "v1"}
