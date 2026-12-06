from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, cast

from aican_kernel.problems import Category, Problem
from pydantic import BaseModel, ConfigDict, ValidationError, create_model
from pydantic_settings import EnvSettingsSource

from aican.configuration.settings import APP_NAME, Settings, read_config

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pydantic import JsonValue
    from pydantic.fields import FieldInfo

ROOT = "settings"


class _Part(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Owned:
    name: str
    model: type[BaseModel]

    @classmethod
    def of(cls, name: str, field: FieldInfo) -> Owned:
        create = cast("Callable[..., type[BaseModel]]", create_model)
        return cls(name=name, model=create(name, __base__=_Part, **{name: (field.annotation, field)}))

    @property
    def required(self) -> bool:
        return self.model.model_fields[self.name].is_required()

    @property
    def schema(self) -> dict[str, JsonValue]:
        whole = cast("dict[str, JsonValue]", self.model.model_json_schema())
        properties = cast("dict[str, JsonValue]", whole["properties"])
        return {"$defs": whole.get("$defs", {}), **cast("dict[str, JsonValue]", properties[self.name])}

    def problems(self, values: Mapping[str, object]) -> tuple[Problem, ...]:
        try:
            _ = self.model.model_validate({key: value for key, value in values.items() if key == self.name})
        except ValidationError as error:
            return tuple(
                _problem(".".join(str(part) for part in each["loc"]), each["msg"])
                for each in error.errors(include_url=False, include_input=False, include_context=False)
            )
        return ()


OWNED: tuple[Owned, ...] = tuple(Owned.of(name, field) for name, field in Settings.model_fields.items())


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    problems: Mapping[str, tuple[Problem, ...]]


def _problem(key: str, message: str) -> Problem:
    return Problem(category=Category.COULD_NOT_START, message=message, detail=key)


def overlaid(file: Mapping[str, object], over: Mapping[str, object]) -> dict[str, object]:
    merged = dict(file)
    for key, value in over.items():
        below = merged.get(key)
        merged[key] = (
            overlaid(cast("Mapping[str, object]", below), cast("Mapping[str, object]", value))
            if isinstance(below, dict) and isinstance(value, dict)
            else value
        )
    return merged


def environment() -> dict[str, object]:
    return EnvSettingsSource(Settings)()


def problems_of(values: Mapping[str, object]) -> dict[str, tuple[Problem, ...]]:
    owned = {each.name for each in OWNED}
    unknown = tuple(_problem(key, "not a section of the settings") for key in sorted(values.keys() - owned))
    found = {each.name: each.problems(values) for each in OWNED}
    return {name: problems for name, problems in {ROOT: unknown, **found}.items() if problems}


def validated(file: Mapping[str, object]) -> Settings | Refused:
    values = overlaid(file, environment())
    problems = problems_of(values)
    if problems:
        return Refused(problems=problems)
    return Settings.model_validate(values)


def report(refused: Refused) -> str:
    return "\n".join(
        f"[{name}]\n" + "\n".join(f"  {problem.detail}: {problem.message}" for problem in problems)
        for name, problems in refused.problems.items()
    )


def load_settings(config_file: Path) -> Settings:
    match validated(read_config(config_file)):
        case Refused() as refused:
            message = f"the settings of {config_file} are refused, so nothing started:\n{report(refused)}"
            raise SystemExit(message)
        case settings:
            return settings


def _untitled(value: JsonValue) -> JsonValue:
    match value:
        case dict():
            return {key: _untitled(item) for key, item in value.items() if key != "title"}
        case list():
            return [_untitled(item) for item in value]
        case _:
            return value


def settings_schema() -> dict[str, JsonValue]:
    schemas = {each.name: each.schema for each in OWNED}
    definitions = {
        name: definition
        for schema in schemas.values()
        for name, definition in cast("dict[str, JsonValue]", schema.get("$defs", {})).items()
    }
    properties = {
        name: {key: item for key, item in schema.items() if key != "$defs"} for name, schema in schemas.items()
    }
    assembled: dict[str, JsonValue] = {
        "type": "object",
        "additionalProperties": False,
        "properties": cast("dict[str, JsonValue]", properties),
        "required": [each.name for each in OWNED if each.required],
        "$defs": definitions,
    }
    return {"title": f"{APP_NAME} settings", **cast("dict[str, JsonValue]", _untitled(assembled))}
