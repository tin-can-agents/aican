from aican_assistant_acp.domain.environment import environment_of
from hypothesis import given
from hypothesis import strategies as st

names = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ_", min_size=1, max_size=4)
environments = st.dictionaries(names, st.text())
listed = st.lists(names).map(tuple)


@given(passed=listed, inherited=environments, explicit=environments)
def test_only_the_variables_named_or_set_reach_the_agent(
    passed: tuple[str, ...], inherited: dict[str, str], explicit: dict[str, str]
) -> None:
    assert set(environment_of(passed, inherited, explicit)) <= set(passed) | set(explicit)


@given(passed=listed, inherited=environments, explicit=environments)
def test_a_variable_set_in_the_settings_always_keeps_its_value(
    passed: tuple[str, ...], inherited: dict[str, str], explicit: dict[str, str]
) -> None:
    assert environment_of(passed, inherited, explicit).items() >= explicit.items()


@given(passed=listed, inherited=environments, explicit=environments)
def test_a_variable_named_but_absent_is_never_passed(
    passed: tuple[str, ...], inherited: dict[str, str], explicit: dict[str, str]
) -> None:
    assert set(environment_of(passed, inherited, explicit)) <= set(inherited) | set(explicit)


@given(passed=listed, inherited=environments)
def test_a_variable_named_and_present_is_passed_with_the_bridge_s_value(
    passed: tuple[str, ...], inherited: dict[str, str]
) -> None:
    expected = {name: value for name, value in inherited.items() if name in passed}
    assert environment_of(passed, inherited, {}) == expected
