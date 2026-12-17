from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice
from aican_local_control_dbus.domain.orders import (
    INTERFACE,
    INTROSPECTABLE,
    Order,
    answer_of,
    choice_of,
    error_name,
    order_of,
)
from hypothesis import given
from hypothesis import strategies as st

choices = st.one_of(
    st.builds(SwitchedTo, transport=st.text()),
    st.builds(AlreadyOn, transport=st.text()),
    st.builds(KeptOn, transport=st.text(), reason=st.text()),
    st.builds(Disallowed, transport=st.text(), allowed=st.lists(st.text()).map(tuple)),
)


@given(st.text(), st.text())
def test_every_call_of_its_interface_is_answered(member: str, signature: str) -> None:
    assert order_of(INTERFACE, member, signature) is not None


@given(st.text().filter(lambda interface: interface not in {INTERFACE, INTROSPECTABLE}), st.text(), st.text())
def test_no_call_of_another_interface_is_an_order(interface: str, member: str, signature: str) -> None:
    assert order_of(interface, member, signature) is None


@given(
    st.text().filter(lambda member: member not in {"Cut", "Pause", "Resume", "Announce", "ChooseTransport"}), st.text()
)
def test_every_member_it_does_not_have_is_unknown(member: str, signature: str) -> None:
    assert order_of(INTERFACE, member, signature) is Order.UNKNOWN


@given(st.text())
def test_every_error_keeps_the_name_of_its_refusal(refusal: str) -> None:
    assert error_name(refusal).endswith(refusal)


@given(choices)
def test_every_choice_of_the_transport_survives_its_answer(choice: TransportChoice) -> None:
    assert choice_of(answer_of(choice)) == choice
