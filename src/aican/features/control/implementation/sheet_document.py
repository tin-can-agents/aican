import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from aican.features.control.domain.action import action_of, document_of
from aican.features.control.domain.calls import served
from aican.features.control.domain.sheet import Command, Hints, Sheet

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

type Accepts = Callable[[str, Mapping[str, object]], bool]


class _Model(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class _Hints(_Model):
    read_only: bool | None = None
    destructive: bool | None = None
    idempotent: bool | None = None
    open_world: bool | None = None


class _Command(_Model):
    name: str
    title: str
    description: str = ""
    parameters: dict[str, JsonValue]
    hints: _Hints = _Hints()
    action: dict[str, JsonValue]


class _Tried(_Model):
    source: str
    outcome: str


class _Sheet(_Model):
    alias: str
    source: str
    tried: tuple[_Tried, ...]
    commands: tuple[_Command, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class StaleSheet:
    alias: str


def _stored(command: Command) -> _Command:
    stored = json.dumps(
        {
            "name": command.name,
            "title": command.title,
            "description": command.description,
            "parameters": command.input_schema,
            "hints": asdict(command.hints),
            "action": document_of(command.action),
        }
    )
    return _Command.model_validate_json(stored)


def _loaded(command: _Command) -> Command | None:
    action = action_of(command.action)
    if action is None or not served(action):
        return None
    return Command(
        name=command.name,
        title=command.title,
        description=command.description,
        input_schema=command.parameters,
        hints=Hints(
            read_only=command.hints.read_only,
            destructive=command.hints.destructive,
            idempotent=command.hints.idempotent,
            open_world=command.hints.open_world,
        ),
        action=action,
    )


def sheet_document(sheet: Sheet) -> str:
    stored = _Sheet(
        alias=sheet.alias,
        source=sheet.source,
        tried=tuple(_Tried(source=each.source, outcome=each.outcome) for each in sheet.tried),
        commands=tuple(map(_stored, sheet.commands)),
    )
    return stored.model_dump_json(indent=2, exclude_defaults=True) + "\n"


def _read(document: str) -> _Sheet | None:
    try:
        return _Sheet.model_validate_json(document)
    except ValidationError:
        return None


def served_commands(document: str | None, accepts: Accepts) -> tuple[Command, ...]:
    sheet = None if document is None else _read(document)
    if sheet is None:
        return ()
    commands = (_loaded(each) for each in sheet.commands if accepts(each.name, each.parameters))
    return tuple(command for command in commands if command is not None)


def stale_sheet(alias: str, document: str | None) -> StaleSheet | None:
    return None if document is None or _read(document) is not None else StaleSheet(alias=alias)
