from typing import Final

from aican_tool_description.commands import Command
from aican_tool_description_dbus.domain.dbus_commands import (
    STANDARD_INTERFACES,
    Argument,
    DbusObject,
    Interface,
    Method,
    Property,
    dbus_commands,
)
from hypothesis import given
from hypothesis import strategies as st

DESTINATION: Final = "org.example.Application"
CARRIED = st.sampled_from(["y", "b", "n", "q", "i", "u", "x", "t", "d", "s", "o", "g", "v", "as", "a{sv}", "(ii)"])
NAMES = st.from_regex(r"[A-Z][A-Za-z]{0,8}", fullmatch=True)
ACCESSES = st.sampled_from(["read", "write", "readwrite"])
COMMANDS_OF_ACCESS: Final = {"read": 1, "write": 1, "readwrite": 2}
ARGUMENTS = st.lists(
    st.builds(Argument, name=st.none() | NAMES, signature=CARRIED),
    max_size=4,
    unique_by=lambda argument: argument.name,
).map(tuple[Argument, ...])
METHODS = st.builds(
    Method,
    name=NAMES,
    arguments=ARGUMENTS,
    returns=st.lists(CARRIED, max_size=3).map(tuple[str, ...]),
    description=st.text(),
)
PROPERTIES = st.builds(Property, name=NAMES, signature=CARRIED, access=ACCESSES, description=st.text())
INTERFACE_NAMES = st.from_regex(r"org\.example\.[A-Z][a-z]{0,8}", fullmatch=True)
INTERFACES = st.builds(
    Interface,
    name=INTERFACE_NAMES,
    methods=st.lists(METHODS, max_size=3).map(tuple[Method, ...]),
    properties=st.lists(PROPERTIES, max_size=3).map(tuple[Property, ...]),
)
OBJECTS = st.lists(
    st.builds(
        DbusObject,
        path=st.from_regex(r"/[a-z]{1,8}", fullmatch=True),
        interfaces=st.lists(INTERFACES, max_size=3).map(tuple[Interface, ...]),
    ),
    max_size=3,
).map(tuple[DbusObject, ...])


def standard(interface: Interface) -> Interface:
    return Interface(
        name=f"{STANDARD_INTERFACES}{interface.name}", methods=interface.methods, properties=interface.properties
    )


def on_object(interface: Interface) -> tuple[DbusObject, ...]:
    return (DbusObject(path="/", interfaces=(interface,)),)


def with_method(method: Method) -> tuple[DbusObject, ...]:
    return on_object(Interface(name="org.example.Own", methods=(method,), properties=()))


def with_property(prop: Property) -> tuple[DbusObject, ...]:
    return on_object(Interface(name="org.example.Own", methods=(), properties=(prop,)))


def only(objects: tuple[DbusObject, ...]) -> Command:
    (command,) = dbus_commands(DESTINATION, objects)
    return command


def expected_count(objects: tuple[DbusObject, ...]) -> int:
    return sum(
        len(interface.methods) + sum(COMMANDS_OF_ACCESS[prop.access] for prop in interface.properties)
        for each in objects
        for interface in each.interfaces
    )


def parameter_names(method: Method) -> list[str]:
    return [argument.name or f"arg{index}" for index, argument in enumerate(method.arguments)]


def unforwardable(method: Method, position: int) -> Method:
    arguments = (
        *method.arguments[:position],
        Argument(name=None, signature="h"),
        *method.arguments[position:],
    )
    return Method(name=method.name, arguments=arguments, returns=method.returns, description=method.description)


def returning_a_file_descriptor(method: Method) -> Method:
    return Method(
        name=method.name, arguments=method.arguments, returns=(*method.returns, "h"), description=method.description
    )


@given(INTERFACES)
def test_a_standard_interface_of_d_bus_gives_no_command(interface: Interface) -> None:
    assert dbus_commands(DESTINATION, on_object(standard(interface))) == ()


@given(OBJECTS)
def test_every_carried_method_gives_one_command_and_every_property_one_per_access(
    objects: tuple[DbusObject, ...],
) -> None:
    assert len(dbus_commands(DESTINATION, objects)) == expected_count(objects)


@given(OBJECTS)
def test_every_command_names_the_destination_it_was_read_from(objects: tuple[DbusObject, ...]) -> None:
    assert all(command.action["destination"] == DESTINATION for command in dbus_commands(DESTINATION, objects))


@given(METHODS)
def test_a_method_is_named_after_its_interface_and_member(method: Method) -> None:
    assert only(with_method(method)).name == f"org.example.Own.{method.name}"


@given(METHODS)
def test_a_method_requires_each_of_its_arguments(method: Method) -> None:
    assert only(with_method(method)).parameters["required"] == parameter_names(method)


@given(METHODS)
def test_a_method_calls_with_the_signatures_of_its_arguments_in_order(method: Method) -> None:
    assert only(with_method(method)).action["signature"] == "".join(argument.signature for argument in method.arguments)


@given(METHODS)
def test_a_method_expects_the_signatures_it_returns_in_order(method: Method) -> None:
    assert only(with_method(method)).action["returns"] == "".join(method.returns)


@given(METHODS, st.data())
def test_a_method_with_any_argument_json_cannot_carry_is_left_out(method: Method, data: st.DataObject) -> None:
    position = data.draw(st.integers(min_value=0, max_value=len(method.arguments)))
    assert dbus_commands(DESTINATION, with_method(unforwardable(method, position))) == ()


@given(METHODS)
def test_a_method_returning_a_file_descriptor_is_left_out(method: Method) -> None:
    assert dbus_commands(DESTINATION, with_method(returning_a_file_descriptor(method))) == ()


@given(PROPERTIES.filter(lambda prop: prop.access == "read"))
def test_reading_a_property_changes_nothing(prop: Property) -> None:
    assert only(with_property(prop)).hints.read_only


@given(PROPERTIES.filter(lambda prop: prop.access == "write"))
def test_setting_a_property_requires_only_its_value(prop: Property) -> None:
    assert only(with_property(prop)).parameters["required"] == ["value"]


@given(PROPERTIES)
def test_a_property_keeps_its_signature(prop: Property) -> None:
    assert all(
        command.action["signature"] == prop.signature for command in dbus_commands(DESTINATION, with_property(prop))
    )
