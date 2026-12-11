from typing import Final

import pytest
from aican_tool_call.ports import Call, Failed
from aican_tool_call_dbus.domain.actions import (
    Access,
    Method,
    MethodCall,
    Property,
    Reading,
    Writing,
    answers,
    carried,
    destination_of,
    known,
)

VLC: Final = "org.mpris.MediaPlayer2.vlc"
INSTANCE: Final = f"{VLC}.instance42"
PLACE: Final = {"destination": VLC, "path": "/org/mpris/MediaPlayer2", "interface": "org.mpris.MediaPlayer2.Player"}
SET_POSITION: Final[dict[str, object]] = {
    "kind": "dbus-method",
    **PLACE,
    "member": "SetPosition",
    "signature": "ox",
    "returns": "",
}
POSITION: Final = {**SET_POSITION, "member": "GetPosition", "signature": "", "returns": "x"}
VOLUME_GET: Final[dict[str, object]] = {
    "kind": "dbus-property",
    **PLACE,
    "property": "Volume",
    "signature": "d",
    "operation": "get",
}
VOLUME_SET: Final = {**VOLUME_GET, "operation": "set"}
LAUNCH: Final[dict[str, object]] = {"kind": "desktop-launch", "entry": "/vlc.desktop", "targets": None}
METHOD: Final = Method(**PLACE, member="SetPosition", signature="ox", returns="")
VOLUME: Final = Property(**PLACE, name="Volume", signature="d")
SCHEMA: Final[dict[str, object]] = {"type": "object", "required": ["TrackId", "Position"]}


def call(
    action: dict[str, object], schema: dict[str, object], arguments: dict[str, object], instance: str | None = None
) -> Call:
    return Call(action=action, parameters=schema, arguments=arguments, instance=instance)


def test_a_method_is_known() -> None:
    assert known(SET_POSITION) == METHOD


def test_a_property_read_is_known() -> None:
    assert known(VOLUME_GET) == Access(target=VOLUME, operation="get")


def test_a_property_written_is_known() -> None:
    assert known(VOLUME_SET) == Access(target=VOLUME, operation="set")


@pytest.mark.parametrize(
    "action",
    [
        {},
        LAUNCH,
        {"kind": "dbus-method"},
        {**SET_POSITION, "member": 3},
        {**VOLUME_GET, "property": None},
        {**VOLUME_GET, "operation": "watch"},
        {**VOLUME_GET, "kind": "property"},
        {**SET_POSITION, "kind": "method"},
    ],
)
def test_anything_else_is_not_known(action: dict[str, object]) -> None:
    assert known(action) is None


@pytest.mark.parametrize("action", [POSITION, VOLUME_GET])
def test_a_method_that_returns_a_value_and_a_property_read_answer(action: dict[str, object]) -> None:
    assert answers(action)


@pytest.mark.parametrize("action", [SET_POSITION, VOLUME_SET, LAUNCH])
def test_anything_else_answers_nothing(action: dict[str, object]) -> None:
    assert not answers(action)


@pytest.mark.parametrize("action", [SET_POSITION, VOLUME_GET])
def test_a_call_names_the_application_it_reaches(action: dict[str, object]) -> None:
    assert destination_of(action) == VLC


def test_a_launch_names_no_application() -> None:
    assert destination_of(LAUNCH) is None


def test_a_method_is_called_with_its_arguments_in_their_order() -> None:
    arguments: dict[str, object] = {"Position": 5, "TrackId": "/org/mpris/track/1"}
    assert carried(call(SET_POSITION, SCHEMA, arguments)) == MethodCall(method=METHOD, values=("/org/mpris/track/1", 5))


def test_a_method_that_returns_a_value_is_called() -> None:
    expected = Method(**PLACE, member="GetPosition", signature="", returns="x")
    assert carried(call(POSITION, {}, {})) == MethodCall(method=expected, values=())


def test_a_method_reaches_the_instance_named() -> None:
    expected = Method(**{**PLACE, "destination": INSTANCE}, member="GetPosition", signature="", returns="x")
    assert carried(call(POSITION, {}, {}, INSTANCE)) == MethodCall(method=expected, values=())


def test_a_method_missing_an_argument_is_refused() -> None:
    assert carried(call(SET_POSITION, SCHEMA, {"Position": 5})) == Failed(reason="missing: TrackId")


def test_every_missing_argument_is_said() -> None:
    assert carried(call(SET_POSITION, SCHEMA, {})) == Failed(reason="missing: TrackId, Position")


def test_a_method_given_an_argument_it_does_not_take_is_refused() -> None:
    arguments: dict[str, object] = {"Position": 5, "TrackId": "/t", "Rate": 2, "Mode": 1}
    assert carried(call(SET_POSITION, SCHEMA, arguments)) == Failed(reason="not taken: Mode, Rate")


@pytest.mark.parametrize("schema", [{}, {"required": "TrackId"}])
def test_a_method_whose_schema_lists_no_argument_takes_none(schema: dict[str, object]) -> None:
    assert carried(call(SET_POSITION, schema, {})) == MethodCall(method=METHOD, values=())


def test_a_listed_argument_that_is_not_a_name_is_ignored() -> None:
    assert carried(call(SET_POSITION, {"required": [1, "Position"]}, {"Position": 5})) == MethodCall(
        method=METHOD, values=(5,)
    )


def test_a_property_is_read_with_nothing() -> None:
    assert carried(call(VOLUME_GET, {}, {})) == Reading(target=VOLUME)


def test_a_property_read_with_something_is_refused() -> None:
    assert carried(call(VOLUME_GET, {}, {"value": 1})) == Failed(reason="not taken: value")


def test_a_property_is_set_to_its_value() -> None:
    assert carried(call(VOLUME_SET, {}, {"value": 0.5})) == Writing(target=VOLUME, value=0.5)


def test_a_property_is_set_on_the_instance_named() -> None:
    expected = Property(**{**PLACE, "destination": INSTANCE}, name="Volume", signature="d")
    assert carried(call(VOLUME_SET, {}, {"value": 0.5}, INSTANCE)) == Writing(target=expected, value=0.5)


def test_a_property_set_without_a_value_is_refused() -> None:
    assert carried(call(VOLUME_SET, {}, {})) == Failed(reason="missing: value")


def test_a_property_set_with_something_else_is_refused() -> None:
    assert carried(call(VOLUME_SET, {}, {"value": 0.5, "rate": 1})) == Failed(reason="not taken: rate")


def test_a_launch_is_not_carried() -> None:
    assert carried(call(LAUNCH, {}, {})) == Failed(reason="this command is not a call on the session bus")
