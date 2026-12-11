from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Literal, TypeIs

from aican_tool_call.ports import Failed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_tool_call.ports import Action, Call

VALUE: Final = "value"


@dataclass(frozen=True, slots=True, kw_only=True)
class Method:
    destination: str
    path: str
    interface: str
    member: str
    signature: str
    returns: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Property:
    destination: str
    path: str
    interface: str
    name: str
    signature: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Access:
    target: Property
    operation: Literal["get", "set"]


@dataclass(frozen=True, slots=True, kw_only=True)
class MethodCall:
    method: Method
    values: tuple[object, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    target: Property


@dataclass(frozen=True, slots=True, kw_only=True)
class Writing:
    target: Property
    value: object


type Known = Method | Access
type Carried = MethodCall | Reading | Writing


def _texts(action: Action, *names: str) -> dict[str, str] | None:
    texts = {name: value for name in names if isinstance(value := action.get(name), str)}
    return texts if len(texts) == len(names) else None


def _method(action: Action) -> Method | None:
    texts = _texts(action, "destination", "path", "interface", "member", "signature", "returns")
    return None if texts is None else Method(**texts)


def _access(action: Action) -> Access | None:
    texts = _texts(action, "destination", "path", "interface", "property", "signature")
    if texts is None:
        return None
    target = Property(
        destination=texts["destination"],
        path=texts["path"],
        interface=texts["interface"],
        name=texts["property"],
        signature=texts["signature"],
    )
    operation = action.get("operation")
    if operation == "get":
        return Access(target=target, operation="get")
    return Access(target=target, operation="set") if operation == "set" else None


def known(action: Action) -> Known | None:
    kind = action.get("kind")
    if kind == "dbus-method":
        return _method(action)
    return _access(action) if kind == "dbus-property" else None


def answers(action: Action) -> bool:
    call = known(action)
    if isinstance(call, Method):
        return bool(call.returns)
    return call is not None and call.operation == "get"


def destination_of(action: Action) -> str | None:
    call = known(action)
    if isinstance(call, Method):
        return call.destination
    return None if call is None else call.target.destination


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _required(parameters: Mapping[str, object]) -> tuple[str, ...]:
    required = parameters.get("required")
    return tuple(each for each in required if isinstance(each, str)) if _is_list(required) else ()


def _unexpected(arguments: Mapping[str, object], required: tuple[str, ...]) -> Failed | None:
    missing = [name for name in required if name not in arguments]
    extra = sorted(name for name in arguments if name not in required)
    if missing:
        return Failed(reason=f"missing: {', '.join(missing)}")
    if extra:
        return Failed(reason=f"not taken: {', '.join(extra)}")
    return None


def _method_call(method: Method, call: Call) -> MethodCall | Failed:
    names = _required(call.parameters)
    reached = method if call.instance is None else replace(method, destination=call.instance)
    return _unexpected(call.arguments, names) or MethodCall(
        method=reached, values=tuple(call.arguments[name] for name in names)
    )


def _property_call(access: Access, call: Call) -> Reading | Writing | Failed:
    target = access.target if call.instance is None else replace(access.target, destination=call.instance)
    if access.operation == "get":
        return _unexpected(call.arguments, ()) or Reading(target=target)
    return _unexpected(call.arguments, (VALUE,)) or Writing(target=target, value=call.arguments[VALUE])


def carried(call: Call) -> Carried | Failed:
    target = known(call.action)
    if target is None:
        return Failed(reason="this command is not a call on the session bus")
    return _method_call(target, call) if isinstance(target, Method) else _property_call(target, call)
