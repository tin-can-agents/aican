from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, ClassVar, cast

from aican_acknowledgement.discovery import acknowledgement_adapter, acknowledgement_names
from aican_agent_output.discovery import agent_output_adapter, agent_output_names
from aican_assistant.discovery import assistant_adapter, assistant_names
from aican_audio_source.discovery import audio_source_adapter, audio_source_names
from aican_effect.discovery import effect_adapter, effect_names
from aican_encoder.discovery import encoder_adapter, encoder_names
from aican_grammar.discovery import grammar_adapter, grammar_names
from aican_input_processor.discovery import input_processor_adapter, input_processor_names
from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.problems import Category, Problem
from aican_local_control.discovery import local_control_adapter, local_control_names
from aican_player.discovery import player_adapter, player_names
from aican_recording.discovery import recording_adapter, recording_names
from aican_speech.discovery import speech_adapter, speech_names
from aican_telemetry_sink.discovery import telemetry_sink_adapter, telemetry_sink_names
from aican_tool_call.discovery import tool_call_adapter, tool_call_names
from aican_tool_description.discovery import tool_description_adapter, tool_description_names
from aican_tool_launch.discovery import tool_launch_adapter, tool_launch_names
from aican_tool_server.discovery import tool_server_adapter, tool_server_names
from aican_tool_sound.discovery import tool_sound_adapter, tool_sound_names
from aican_tool_watch.discovery import tool_watch_adapter, tool_watch_names
from aican_transcriber.discovery import transcriber_adapter, transcriber_names
from aican_transport.discovery import transport_adapter, transport_names
from aican_turn_detector.discovery import turn_detector_adapter, turn_detector_names
from aican_voice_detector.discovery import voice_detector_adapter, voice_detector_names
from pydantic import BaseModel, ConfigDict, ValidationError, create_model
from pydantic_settings import EnvSettingsSource

from aican.configuration.declarations import described_by, problems_of_keys
from aican.configuration.settings import (
    APP_NAME,
    REMOVED_ROOT_KEYS,
    AcknowledgementSettings,
    AgentOutputSettings,
    AssistantSettings,
    ChannelsSettings,
    ClipsSourceSettings,
    CommandSheetsSettings,
    EffectsSettings,
    EndOfTurnSettings,
    GrammarSettings,
    HoldMusicSettings,
    InputProcessingSettings,
    ListeningSettings,
    LocalControlSettings,
    PlayerSettings,
    RecordingSettings,
    Settings,
    SpeechRecognitionSettings,
    SpeechSynthesisSettings,
    StartupMusicSettings,
    TabledSection,
    TelemetrySettings,
    ToolCallsSettings,
    ToolLaunchSettings,
    ToolServerSettings,
    ToolSettings,
    ToolSoundSettings,
    ToolWatchSettings,
    TransportSettings,
    UnderstandingSettings,
    VoiceActivitySettings,
    read_config,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from aican_kernel.adapter import Adapter, Section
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
class Adapted:
    name: str
    model: type[TabledSection]
    find: Callable[[str], Adapter[object] | Unknown | Unfit]
    names: Callable[[], tuple[str, ...]]
    port: str
    within: tuple[str, ...] = ()

    @property
    def prefix(self) -> str:
        return "".join(f"{step}." for step in self.within)

    def _default(self) -> TabledSection:
        if not self.within:
            return self.model.model_validate({})
        found = cast("object", Settings.model_fields[self.name].get_default(call_default_factory=True))
        for step in self.within:
            found = cast("object", getattr(found, step))
        return cast("TabledSection", found)

    def chosen(self, values: Mapping[str, object]) -> TabledSection:
        found: object = values.get(self.name)
        for step in self.within:
            found = cast("Mapping[str, object]", found).get(step) if isinstance(found, dict) else None
        return self._default() if found is None else self.model.model_validate(found)

    def _of(
        self, key: str, adapter: str, found: Adapter[object] | Unknown | Unfit, tables: dict[str, object]
    ) -> tuple[Problem, ...]:
        match found:
            case Unknown(known=known):
                return (
                    _problem(
                        f"{self.prefix}{key}",
                        f"no adapter named {adapter} is installed; installed: {', '.join(known)}",
                    ),
                )
            case Unfit(value=value):
                return (
                    _problem(
                        f"{self.prefix}{key}", f"{adapter} is registered as {value}, which does not fill this step"
                    ),
                )
            case usable:
                table = tables.get(adapter, {})
                if not isinstance(table, dict):
                    return (_problem(f"{self.prefix}{adapter}", "must be a table"),)
                return tuple(
                    replace(
                        problem,
                        detail=f"{self.prefix}{adapter}.{problem.detail}"
                        if problem.detail
                        else f"{self.prefix}{adapter}",
                    )
                    for problem in usable.problems(cast("Mapping[str, object]", table))
                )

    def used(self, values: Mapping[str, object]) -> frozenset[str]:
        return frozenset(f"{self.port}.{adapter}" for adapter in self.chosen(values).named())

    def _strays(self, chosen: TabledSection, named: dict[str, str]) -> tuple[Problem, ...]:
        tables = chosen.tables()
        keys = sorted(tables.keys() - named.keys())
        if chosen.any_installed:
            return tuple(problem for key in keys for problem in self._of(key, key, self.find(key), tables))
        adapter = next(iter(named))
        return tuple(_problem(f"{self.prefix}{key}", f"not a section of the adapter chosen, {adapter}") for key in keys)

    def problems(self, values: Mapping[str, object]) -> tuple[Problem, ...]:
        chosen = self.chosen(values)
        tables, named = chosen.tables(), chosen.named()
        found = {adapter: self.find(adapter) for adapter in named}
        own = tuple(
            problem for adapter, key in named.items() for problem in self._of(key, adapter, found[adapter], tables)
        )
        if any(isinstance(each, Unknown | Unfit) for each in found.values()):
            return own
        return self._strays(chosen, named) + own

    def documented(self, schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
        installed = {name: self.find(name) for name in self.names()}
        tables = {
            name: dict(found.schema) for name, found in installed.items() if not isinstance(found, Unknown | Unfit)
        }
        definitions = dict(cast("dict[str, JsonValue]", schema.get("$defs", {})))
        for table in tables.values():
            definitions |= cast("dict[str, JsonValue]", table.get("$defs", {}))
        reference = cast("str", schema["$ref"]).rsplit("/", maxsplit=1)[-1]
        for step in self.within:
            section_so_far = cast("dict[str, JsonValue]", definitions[reference])
            properties = cast("dict[str, JsonValue]", section_so_far["properties"])
            reference = cast("str", cast("dict[str, JsonValue]", properties[step])["$ref"]).rsplit("/", maxsplit=1)[-1]
        section = dict(cast("dict[str, JsonValue]", definitions[reference]))
        section["properties"] = {
            **cast("dict[str, JsonValue]", section.get("properties", {})),
            **{
                name: cast(
                    "JsonValue",
                    {"description": f"The settings of the {name} adapter, which only that adapter reads."}
                    | {key: value for key, value in table.items() if key not in {"$defs", "$schema"}},
                )
                for name, table in tables.items()
            },
        }
        return {**schema, "$defs": {**definitions, reference: section}}


ADAPTED: dict[str, tuple[Adapted, ...]] = {
    "acknowledgement": (
        Adapted(
            name="acknowledgement",
            model=AcknowledgementSettings,
            find=acknowledgement_adapter,
            port="acknowledgement",
            names=acknowledgement_names,
        ),
    ),
    "agent_output": (
        Adapted(
            name="agent_output",
            model=AgentOutputSettings,
            find=agent_output_adapter,
            port="agent_output",
            names=agent_output_names,
        ),
    ),
    "assistant": (
        Adapted(
            name="assistant", model=AssistantSettings, find=assistant_adapter, port="assistant", names=assistant_names
        ),
    ),
    "grammar": (
        Adapted(name="grammar", model=GrammarSettings, find=grammar_adapter, port="grammar", names=grammar_names),
    ),
    "local_control": (
        Adapted(
            name="local_control",
            model=LocalControlSettings,
            find=local_control_adapter,
            port="local_control",
            names=local_control_names,
        ),
    ),
    "tool_watch": (
        Adapted(
            name="tool_watch",
            model=ToolWatchSettings,
            find=tool_watch_adapter,
            port="tool_watch",
            names=tool_watch_names,
        ),
    ),
    "understanding": (
        Adapted(
            name="understanding", model=UnderstandingSettings, find=encoder_adapter, port="encoder", names=encoder_names
        ),
    ),
    "tool_calls": (
        Adapted(
            name="tool_calls", model=ToolCallsSettings, find=tool_call_adapter, port="tool_call", names=tool_call_names
        ),
    ),
    "command_sheets": (
        Adapted(
            name="command_sheets",
            model=CommandSheetsSettings,
            find=tool_description_adapter,
            port="tool_description",
            names=tool_description_names,
        ),
    ),
    "tool_launch": (
        Adapted(
            name="tool_launch",
            model=ToolLaunchSettings,
            find=tool_launch_adapter,
            port="tool_launch",
            names=tool_launch_names,
        ),
    ),
    "tool_server": (
        Adapted(
            name="tool_server",
            model=ToolServerSettings,
            find=tool_server_adapter,
            port="tool_server",
            names=tool_server_names,
        ),
    ),
    "input_processing": (
        Adapted(
            name="input_processing",
            model=InputProcessingSettings,
            find=input_processor_adapter,
            port="input_processor",
            names=input_processor_names,
        ),
    ),
    "end_of_turn": (
        Adapted(
            name="end_of_turn",
            model=EndOfTurnSettings,
            find=turn_detector_adapter,
            port="turn_detector",
            names=turn_detector_names,
        ),
    ),
    "speech_recognition": (
        Adapted(
            name="speech_recognition",
            model=SpeechRecognitionSettings,
            find=transcriber_adapter,
            port="transcriber",
            names=transcriber_names,
        ),
    ),
    "voice_activity": (
        Adapted(
            name="voice_activity",
            model=VoiceActivitySettings,
            find=voice_detector_adapter,
            port="voice_detector",
            names=voice_detector_names,
        ),
    ),
    "speech_synthesis": (
        Adapted(
            name="speech_synthesis",
            model=SpeechSynthesisSettings,
            find=speech_adapter,
            port="speech",
            names=speech_names,
        ),
    ),
    "recording": (
        Adapted(
            name="recording", model=RecordingSettings, find=recording_adapter, port="recording", names=recording_names
        ),
    ),
    "telemetry": (
        Adapted(
            name="telemetry",
            model=TelemetrySettings,
            find=telemetry_sink_adapter,
            port="telemetry_sink",
            names=telemetry_sink_names,
        ),
    ),
    "tool_sound": (
        Adapted(
            name="tool_sound",
            model=ToolSoundSettings,
            find=tool_sound_adapter,
            port="tool_sound",
            names=tool_sound_names,
        ),
    ),
    "transport": (
        Adapted(
            name="transport", model=TransportSettings, find=transport_adapter, port="transport", names=transport_names
        ),
    ),
    "hold_music": (
        Adapted(
            name="hold_music",
            model=HoldMusicSettings,
            find=audio_source_adapter,
            port="audio_source",
            names=audio_source_names,
        ),
        Adapted(
            name="hold_music",
            model=StartupMusicSettings,
            find=audio_source_adapter,
            port="audio_source",
            names=audio_source_names,
            within=("startup",),
        ),
    ),
    "listening": (
        Adapted(
            name="listening",
            model=ListeningSettings,
            find=audio_source_adapter,
            port="audio_source",
            names=audio_source_names,
        ),
    ),
    "player": (Adapted(name="player", model=PlayerSettings, find=player_adapter, port="player", names=player_names),),
    "channels": tuple(
        Adapted(
            name="channels",
            model=EffectsSettings,
            find=effect_adapter,
            port="effect",
            names=effect_names,
            within=(channel, "effects"),
        )
        for channel in ChannelsSettings.model_fields
    ),
    "clips": (
        Adapted(
            name="clips",
            model=ClipsSourceSettings,
            find=audio_source_adapter,
            port="audio_source",
            names=audio_source_names,
            within=("source",),
        ),
    ),
}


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


def _own_problems(values: Mapping[str, object]) -> dict[str, tuple[Problem, ...]]:
    return {each.name: each.problems(values) for each in OWNED}


def _named(index: int, problem: Problem) -> Problem:
    return replace(problem, detail=".".join(part for part in ("tools", str(index), problem.detail) if part))


def _tool_problems(values: Mapping[str, object]) -> tuple[Problem, ...]:
    adapters = described_by(())
    tables = cast("list[dict[str, object]]", values.get("tools", []))
    return tuple(
        _named(index, problem)
        for index, table in enumerate(tables)
        for problem in problems_of_keys(ToolSettings.model_validate(table).read_by_sources(), adapters)
    )


def problems_of(values: Mapping[str, object]) -> dict[str, tuple[Problem, ...]]:
    owned = {each.name for each in OWNED}
    unknown = tuple(
        _problem(key, REMOVED_ROOT_KEYS.get(key, "not a section of the settings"))
        for key in sorted(values.keys() - owned)
    )
    found = _own_problems(values)
    found |= {
        name: tuple(problem for each in adapted for problem in each.problems(values))
        for name, adapted in ADAPTED.items()
        if not found[name]
    }
    found |= {"tools": found["tools"] or _tool_problems(values)}
    return {name: problems for name, problems in {ROOT: unknown, **found}.items() if problems}


def _sections_of(port: str, adapter: str, values: Mapping[str, object]) -> dict[str, Section]:
    return {
        f"{each.name}{''.join(f'.{step}' for step in each.within)}": cast("Section", table)
        for adapted in ADAPTED.values()
        for each in adapted
        if each.port == port and (table := each.chosen(values).tables().get(adapter)) is not None
    }


def chosen_adapters(file: Mapping[str, object]) -> frozenset[str] | Refused:
    values = overlaid(file, environment())
    problems = {name: found for name, found in _own_problems(values).items() if found}
    if problems:
        return Refused(problems=problems)
    return frozenset(name for adapted in ADAPTED.values() for each in adapted for name in each.used(values))


def adapter_sections(file: Mapping[str, object], port: str, adapter: str) -> Mapping[str, Section] | Refused:
    values = overlaid(file, environment())
    problems = problems_of(values)
    if problems:
        return Refused(problems=problems)
    return _sections_of(port, adapter, values)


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


def _with_the_keys_of_the_sources(schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    tool = definitions["ToolSettings"]
    read = [cast("dict[str, JsonValue]", dict(each.tool_schema)) for each in described_by(()).values()]
    properties = [cast("dict[str, JsonValue]", each["properties"]) for each in (tool, *read)]
    defined = [cast("dict[str, JsonValue]", each.get("$defs", {})) for each in read]
    whole: dict[str, JsonValue] = {
        **tool,
        "additionalProperties": False,
        "properties": {name: field for each in properties for name, field in each.items()},
    }
    return {
        **schema,
        "$defs": {
            **definitions,
            **{name: definition for each in defined for name, definition in each.items()},
            "ToolSettings": whole,
        },
    }


def _documented(owned: Owned) -> dict[str, JsonValue]:
    if owned.name == "tools":
        return _with_the_keys_of_the_sources(owned.schema)
    schema = owned.schema
    for adapted in ADAPTED.get(owned.name, ()):
        schema = adapted.documented(schema)
    return schema


def settings_schema() -> dict[str, JsonValue]:
    schemas = {each.name: _documented(each) for each in OWNED}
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
