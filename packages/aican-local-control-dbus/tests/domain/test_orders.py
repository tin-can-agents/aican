import pytest
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice
from aican_local_control_dbus.domain.orders import Answer, Order, answer_of, choice_of, error_name, order_of

BRIDGE = "io.github.tin_can_agents.Aican"
INTROSPECTABLE = "org.freedesktop.DBus.Introspectable"


@pytest.mark.parametrize(
    ("interface", "member", "signature", "order"),
    [
        (BRIDGE, "Cut", "", Order.CUT),
        (BRIDGE, "Pause", "", Order.PAUSE),
        (BRIDGE, "Resume", "", Order.RESUME),
        (BRIDGE, "Announce", "ss", Order.ANNOUNCE),
        (BRIDGE, "ChooseTransport", "s", Order.CHOOSE_TRANSPORT),
        (INTROSPECTABLE, "Introspect", "", Order.DESCRIBE),
    ],
)
def test_a_call_of_the_bridge_is_an_order(interface: str, member: str, signature: str, order: Order) -> None:
    assert order_of(interface, member, signature) is order


@pytest.mark.parametrize(
    ("member", "signature"),
    [("Cut", "s"), ("Announce", "s"), ("Resume", "s"), ("ChooseTransport", ""), ("Reload", ""), ("", ""), (None, "")],
)
def test_another_call_of_its_interface_is_unknown(member: str | None, signature: str) -> None:
    assert order_of(BRIDGE, member, signature) is Order.UNKNOWN


@pytest.mark.parametrize("interface", [None, "", "org.freedesktop.DBus.Peer", INTROSPECTABLE])
def test_a_call_of_another_interface_is_not_for_the_bridge(interface: str | None) -> None:
    assert order_of(interface, "Cut", "") is None


def test_a_refusal_is_an_error_of_the_bridge() -> None:
    assert error_name("UnknownKind") == "io.github.tin_can_agents.Aican.Error.UnknownKind"


CHOICES: list[tuple[TransportChoice, Answer]] = [
    (SwitchedTo(transport="pipewire"), ("switched", "pipewire", "", [])),
    (AlreadyOn(transport="mumble"), ("already_on", "mumble", "", [])),
    (KeptOn(transport="mumble", reason="pipewire could not open"), ("kept", "mumble", "pipewire could not open", [])),
    (
        Disallowed(transport="livekit", allowed=("mumble", "pipewire")),
        ("disallowed", "livekit", "", ["mumble", "pipewire"]),
    ),
]


@pytest.mark.parametrize(("choice", "answer"), CHOICES)
def test_a_choice_of_the_transport_is_answered_with_its_outcome(choice: TransportChoice, answer: Answer) -> None:
    assert answer_of(choice) == answer


@pytest.mark.parametrize(("choice", "answer"), CHOICES)
def test_the_answer_to_a_choice_of_the_transport_gives_back_its_outcome(
    choice: TransportChoice, answer: Answer
) -> None:
    assert choice_of(answer) == choice


def test_an_answer_of_an_unknown_outcome_keeps_the_transport_with_what_was_answered() -> None:
    assert choice_of(("moved", "mumble", "", [])) == KeptOn(
        transport="mumble", reason="the bridge answered an outcome this program does not know: moved"
    )
