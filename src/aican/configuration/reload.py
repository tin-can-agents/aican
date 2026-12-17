import tomllib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, cast

from aican_assistant.discovery import assistant_adapter
from aican_kernel.discovery import installed_entry_points
from pydantic import BaseModel, ValidationError

from aican.configuration.sections import Refused, report, validated
from aican.configuration.settings import AdaptedSection

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from aican.configuration.settings import (
        AssistantSettings,
        HoldMusicSettings,
        Settings,
        Tools,
        ToolSettings,
        TransportSettings,
    )

ENVIRONMENT_PREFIX: Final = "AICAN_"
NESTED_DELIMITER: Final = "__"
ABSENT: Final = object()


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    settings: Settings
    file: Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Overridden:
    key: str
    variable: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAllowed:
    transport: str
    allowed: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloaded:
    settings: Settings
    file: Mapping[str, object]
    applied: tuple[str, ...]
    restart: tuple[str, ...]
    refused: tuple[str, ...]
    overridden: tuple[Overridden, ...]
    not_allowed: NotAllowed | None


@dataclass(slots=True, kw_only=True)
class Configuration:
    path: Path
    loaded: Loaded
    chosen: str | None = None


def with_transport(loaded: Loaded, adapter: str) -> Loaded:
    transport = loaded.settings.transport.model_copy(update={"adapter": adapter})
    return replace(loaded, settings=loaded.settings.model_copy(update={"transport": transport}))


def read_settings(config_file: Path) -> Loaded | Unreadable:
    try:
        file = cast("dict[str, object]", tomllib.loads(config_file.read_text(encoding="utf-8")))
    except OSError as error:
        return Unreadable(reason=f"cannot read {config_file}: {error.strerror}")
    except tomllib.TOMLDecodeError as error:
        return Unreadable(reason=f"{config_file} is not valid TOML: {error}")
    installed_entry_points.cache_clear()
    match validated(file):
        case Refused() as refused:
            return Unreadable(reason=report(refused).replace("\n", " "))
        case settings:
            return Loaded(settings=settings, file=file)


def leaves(value: object, prefix: str = "") -> dict[str, object]:
    if not isinstance(value, dict):
        return {prefix: value}
    items = cast("dict[str, object]", value).items()
    return {
        key: leaf for name, item in items for key, leaf in leaves(item, f"{prefix}.{name}" if prefix else name).items()
    }


def changed(before: Mapping[str, object], after: Mapping[str, object]) -> tuple[str, ...]:
    return tuple(
        sorted(key for key in before.keys() | after.keys() if before.get(key, ABSENT) != after.get(key, ABSENT))
    )


def _reloadable(model: BaseModel) -> frozenset[str]:
    return cast("frozenset[str]", getattr(model, "reloadable", frozenset[str]()))


def keeps_adapter(running: AdaptedSection, loaded: AdaptedSection) -> bool:
    return "adapter" not in changed(dict(running), dict(loaded))


def _tables(running: BaseModel, loaded: BaseModel) -> frozenset[str]:
    reloads = cast("bool", getattr(running, "reloads_tables", False))
    if not (reloads and isinstance(running, AdaptedSection) and isinstance(loaded, AdaptedSection)):
        return frozenset()
    return frozenset(running.tables()) | frozenset(loaded.tables()) if keeps_adapter(running, loaded) else frozenset()


def _valid(model: BaseModel) -> bool:
    try:
        _ = type(model).model_validate(dict(model))
    except ValidationError:
        return False
    return True


def _applied[M: BaseModel](running: M, updates: Mapping[str, object]) -> M:
    whole = running.model_copy(update=updates)
    if _valid(whole):
        return whole
    kept = running
    for key, value in updates.items():
        candidate = kept.model_copy(update={key: value})
        kept = candidate if _valid(candidate) else kept
    return kept


def _value(model: BaseModel, key: str) -> object:
    if key in type(model).model_fields:
        return cast("object", getattr(model, key))
    return cast("object", (model.model_extra or {}).get(key, {}))


def _replaced(model: BaseModel) -> bool:
    return cast("bool", getattr(model, "replaced", False))


def _kept(model: BaseModel) -> frozenset[str]:
    return cast("frozenset[str]", getattr(model, "kept", frozenset[str]()))


def _taken_whole(running: BaseModel, loaded: BaseModel) -> BaseModel:
    kept = {key: _value(running, key) for key in _kept(loaded)}
    whole = loaded.model_copy(update=kept)
    return whole if _valid(whole) else running


def _table(section: AdaptedSection) -> dict[str, object]:
    return cast("dict[str, object]", section.tables().get(section.adapter, {}))


def _in_table(running: AdaptedSection, loaded: AdaptedSection, live: frozenset[str]) -> AdaptedSection:
    if not keeps_adapter(running, loaded):
        return running
    kept = {key: value for key, value in _table(running).items() if key not in live}
    taken_live = {key: value for key, value in _table(loaded).items() if key in live}
    table = kept | taken_live
    return running if table == _table(running) else running.model_copy(update={running.adapter: table})


def _assistant(running: AssistantSettings, loaded: AssistantSettings) -> AdaptedSection:
    live = cast("frozenset[str]", getattr(assistant_adapter(running.adapter), "reloadable", frozenset[str]()))
    return _in_table(running, loaded, live)


def _reloadable_in_table(model: BaseModel) -> frozenset[str]:
    return cast("frozenset[str]", getattr(model, "reloadable_in_table", frozenset[str]()))


def _transport(running: TransportSettings, loaded: TransportSettings) -> AdaptedSection:
    allowed = running.allowed
    transport = loaded.adapter
    if keeps_adapter(running, loaded) or transport not in allowed:
        return _in_table(running, loaded, running.reloadable_in_table)
    switched = loaded.model_copy(update={"allowed": running.allowed})
    return switched if _valid(switched) else running


def _retuned(running: object, loaded: object) -> object:
    if not (isinstance(running, BaseModel) and isinstance(loaded, BaseModel)):
        return loaded
    if cast("bool", getattr(running, "adapter_names_what_reloads", False)):
        return _assistant(cast("AssistantSettings", running), cast("AssistantSettings", loaded))
    if _reloadable_in_table(running):
        return _transport(cast("TransportSettings", running), cast("TransportSettings", loaded))
    if _replaced(loaded):
        return _taken_whole(running, loaded)
    keys = _reloadable(running) | _tables(running, loaded)
    return _applied(running, {key: _retuned(_value(running, key), _value(loaded, key)) for key in sorted(keys)})


def _tools(running: Tools, loaded: Tools) -> Tools:
    declared = {tool.alias: tool for tool in loaded}
    return tuple(cast("ToolSettings", _retuned(tool, declared.get(tool.alias, tool))) for tool in running)


def tuned(running: Settings, loaded: Settings) -> Settings:
    settings = cast("Settings", _retuned(running, loaded))
    return settings.model_copy(update={"tools": _tools(running.tools, loaded.tools)})


def _key_of(variable: str) -> str | None:
    if not variable.upper().startswith(ENVIRONMENT_PREFIX):
        return None
    return variable[len(ENVIRONMENT_PREFIX) :].lower().replace(NESTED_DELIMITER, ".")


def _covers(key: str, variable: str) -> bool:
    set_key = _key_of(variable)
    return set_key is not None and (key == set_key or key.startswith(f"{set_key}."))


def overridden(
    before: Mapping[str, object], after: Mapping[str, object], environ: Mapping[str, str]
) -> tuple[Overridden, ...]:
    return tuple(
        Overridden(key=key, variable=variable)
        for key in changed(leaves(before), leaves(after))
        for variable in sorted(environ)
        if _covers(key, variable)
    )


def _values(settings: Settings) -> dict[str, object]:
    return leaves(settings.model_dump())


def _not_allowed(running: Settings, loaded: Settings) -> NotAllowed | None:
    allowed = running.transport.allowed
    transport = loaded.transport.adapter
    return None if transport in allowed else NotAllowed(transport=transport, allowed=allowed)


def reloaded(*, running: Loaded, loaded: Loaded, environ: Mapping[str, str]) -> Reloaded:
    settings = tuned(running.settings, loaded.settings)
    return Reloaded(
        settings=settings,
        file=loaded.file,
        applied=changed(_values(running.settings), _values(settings)),
        restart=changed(_values(settings), _values(loaded.settings)),
        refused=(),
        overridden=overridden(running.file, loaded.file, environ),
        not_allowed=_not_allowed(running.settings, loaded.settings),
    )


def taken(reload: Reloaded, *, running: Settings, settings: Settings) -> Reloaded:
    return replace(
        reload,
        settings=settings,
        applied=changed(_values(running), _values(settings)),
        refused=changed(_values(settings), _values(reload.settings)),
    )


def voice_changed(before: Settings, after: Settings) -> bool:
    return (before.speech_synthesis, before.channels.voice.effects) != (
        after.speech_synthesis,
        after.channels.voice.effects,
    )


def kept(settings: Settings, running: Settings, name: str) -> Settings:
    return settings.model_copy(update={name: _value(running, name)})


def kept_voice(settings: Settings, *, running: Settings) -> Settings:
    voice = settings.channels.voice.model_copy(update={"effects": running.channels.voice.effects})
    return settings.model_copy(
        update={
            "speech_synthesis": running.speech_synthesis,
            "channels": settings.channels.model_copy(update={"voice": voice}),
        }
    )


def _without_delay(settings: Settings) -> HoldMusicSettings:
    return settings.hold_music.model_copy(update={"delay": 0.0})


def hold_music_changed(before: Settings, after: Settings) -> bool:
    return _without_delay(before) != _without_delay(after)


def logging_changed(before: Settings, after: Settings) -> bool:
    return (before.logging, before.log_retention) != (after.logging, after.log_retention)


def kept_logging(settings: Settings, *, running: Settings) -> Settings:
    return settings.model_copy(update={"logging": running.logging, "log_retention": running.log_retention})
