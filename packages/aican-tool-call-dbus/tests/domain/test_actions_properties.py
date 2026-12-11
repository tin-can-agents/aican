from aican_tool_call.ports import Call, Failed
from aican_tool_call_dbus.domain.actions import MethodCall, carried, known
from hypothesis import given
from hypothesis import strategies as st

NAMES = st.lists(st.text(min_size=1), unique=True)
DOCUMENTS = st.dictionaries(
    st.sampled_from(["kind", "destination", "path", "interface", "member", "property", "signature", "operation"]),
    st.sampled_from(["dbus-method", "dbus-property", "get", "set", "x", ""]) | st.none() | st.integers(),
)
METHOD = {
    "kind": "dbus-method",
    "destination": "org.example.App",
    "path": "/",
    "interface": "org.example",
    "member": "Do",
    "signature": "",
    "returns": "",
}


def call(names: list[str], arguments: dict[str, object]) -> Call:
    return Call(action=METHOD, parameters={"required": names}, arguments=arguments, instance=None)


def values_of(carry: object) -> tuple[object, ...] | None:
    return carry.values if isinstance(carry, MethodCall) else None


@given(NAMES)
def test_a_method_takes_the_arguments_it_requires_in_their_order(names: list[str]) -> None:
    assert values_of(carried(call(names, {name: name for name in reversed(names)}))) == tuple(names)


@given(NAMES, st.text(min_size=1))
def test_a_method_never_takes_an_argument_it_does_not_require(names: list[str], extra: str) -> None:
    arguments: dict[str, object] = dict.fromkeys([*names, extra], 1)
    assert isinstance(carried(call(names, arguments)), Failed) == (extra not in names)


@given(DOCUMENTS)
def test_an_action_that_is_not_known_is_never_carried(action: dict[str, object]) -> None:
    carry = carried(Call(action=action, parameters={}, arguments={}, instance=None))
    assert isinstance(carry, Failed) or known(action) is not None
