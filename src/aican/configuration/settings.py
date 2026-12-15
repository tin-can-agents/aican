import tomllib
from dataclasses import fields
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Final, Literal, Self, cast, override

from aican_acknowledgement.settings import DEFAULT_ADAPTER as ACKNOWLEDGEMENT_DEFAULT_ADAPTER
from aican_acknowledgement.settings import DEFAULT_FALLBACK as ACKNOWLEDGEMENT_DEFAULT_FALLBACK
from aican_acknowledgement.settings import SCHEMA as ACKNOWLEDGEMENT_SCHEMA
from aican_agent_output.settings import DEFAULT_ADAPTERS as AGENT_OUTPUT_DEFAULT_ADAPTERS
from aican_agent_output.settings import DEFAULT_HISTORY as AGENT_OUTPUT_DEFAULT_HISTORY
from aican_agent_output.settings import DEFAULT_RETENTION as AGENT_OUTPUT_DEFAULT_RETENTION
from aican_agent_output.settings import SCHEMA as AGENT_OUTPUT_SCHEMA
from aican_assistant.settings import DEFAULT_ADAPTER as ASSISTANT_DEFAULT_ADAPTER
from aican_assistant.settings import SCHEMA as ASSISTANT_SCHEMA
from aican_effect.settings import DEFAULT_ADAPTER as EFFECT_DEFAULT_ADAPTER
from aican_effect.settings import SCHEMA as EFFECT_SCHEMA
from aican_encoder.settings import DEFAULT_ADAPTER as ENCODER_DEFAULT_ADAPTER
from aican_encoder.settings import SCHEMA as ENCODER_SCHEMA
from aican_grammar.settings import DEFAULT_ADAPTER as GRAMMAR_DEFAULT_ADAPTER
from aican_grammar.settings import SCHEMA as GRAMMAR_SCHEMA
from aican_input_processor.settings import DEFAULT_ADAPTER as INPUT_PROCESSOR_DEFAULT_ADAPTER
from aican_input_processor.settings import SCHEMA as INPUT_PROCESSOR_SCHEMA
from aican_local_control.settings import DEFAULT_ADAPTER as LOCAL_CONTROL_DEFAULT_ADAPTER
from aican_local_control.settings import DEFAULT_UNINTERRUPTIBLE_FOR
from aican_local_control.settings import SCHEMA as LOCAL_CONTROL_SCHEMA
from aican_recording.settings import DEFAULT_ADAPTER as RECORDING_DEFAULT_ADAPTER
from aican_recording.settings import (
    DEFAULT_JITTER,
    DEFAULT_LONGEST,
    DEFAULT_PATIENCE,
    DEFAULT_RETENTION,
    DEFAULT_SILENCE,
)
from aican_recording.settings import SCHEMA as RECORDING_SCHEMA
from aican_speech.settings import DEFAULT_ADAPTER as SPEECH_DEFAULT_ADAPTER
from aican_speech.settings import SCHEMA as SPEECH_SCHEMA
from aican_telemetry_sink.settings import DEFAULT_ADAPTER as TELEMETRY_DEFAULT_ADAPTER
from aican_telemetry_sink.settings import SCHEMA as TELEMETRY_SCHEMA
from aican_tool_call.settings import DEFAULT_ADAPTERS as TOOL_CALL_DEFAULT_ADAPTERS
from aican_tool_call.settings import SCHEMA as TOOL_CALL_SCHEMA
from aican_tool_description.settings import DEFAULT_SOURCES as TOOL_DESCRIPTION_DEFAULT_SOURCES
from aican_tool_description.settings import SCHEMA as TOOL_DESCRIPTION_SCHEMA
from aican_tool_launch.settings import DEFAULT_ADAPTERS as TOOL_LAUNCH_DEFAULT_ADAPTERS
from aican_tool_launch.settings import SCHEMA as TOOL_LAUNCH_SCHEMA
from aican_tool_server.settings import DEFAULT_ADAPTER as TOOL_SERVER_DEFAULT_ADAPTER
from aican_tool_server.settings import SCHEMA as TOOL_SERVER_SCHEMA
from aican_tool_sound.settings import DEFAULT_ADAPTER as TOOL_SOUND_DEFAULT_ADAPTER
from aican_tool_sound.settings import HELD as TOOL_SOUND_HELD
from aican_tool_sound.settings import SCHEMA as TOOL_SOUND_SCHEMA
from aican_tool_watch.settings import DEFAULT_ADAPTER as TOOL_WATCH_DEFAULT_ADAPTER
from aican_tool_watch.settings import SCHEMA as TOOL_WATCH_SCHEMA
from aican_transcriber.settings import DEFAULT_ADAPTER as TRANSCRIBER_DEFAULT_ADAPTER
from aican_transcriber.settings import SCHEMA as TRANSCRIBER_SCHEMA
from aican_transport.capabilities import Capabilities
from aican_transport.settings import DEFAULT_REFERENCE_DELAY, LISTENED, REFERENCE_DELAY
from aican_transport.settings import SCHEMA as TRANSPORT_SCHEMA
from aican_turn_detector.settings import DEFAULT_ADAPTER as TURN_DETECTOR_DEFAULT_ADAPTER
from aican_turn_detector.settings import SCHEMA as TURN_DETECTOR_SCHEMA
from aican_voice_detector.settings import DEFAULT_ADAPTER as VOICE_DETECTOR_DEFAULT_ADAPTER
from aican_voice_detector.settings import SCHEMA as VOICE_DETECTOR_SCHEMA
from platformdirs import (
    user_cache_path,
    user_config_path,
    user_data_path,
    user_log_path,
    user_state_path,
)
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeFloat,
    NonPositiveFloat,
    PositiveFloat,
    PositiveInt,
    model_validator,
)
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from pydantic.config import JsonDict

APP_NAME = "aican"

type Language = Literal["ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt"]

LANGUAGES: tuple[Language, ...] = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")
DEFAULT_LANGUAGE: Language = "en"
DEFAULT_LOG_FILE = user_log_path(APP_NAME) / f"{APP_NAME}.log"

type Retention = PositiveInt | Literal["forever"]


def _keys_of(data: object) -> set[str]:
    return {str(key) for key in cast("dict[object, object]", data)} if isinstance(data, dict) else set()


def _refused_if_removed(data: object, removed_keys: dict[str, str]) -> object:
    removed = sorted(removed_keys.keys() & _keys_of(data))
    if removed:
        raise ValueError("; ".join(removed_keys[key] for key in removed))
    return data


def _shared(schema: Mapping[str, object], key: str) -> str:
    properties = cast("dict[str, dict[str, str]]", schema["properties"])
    return properties[key]["description"]


def _without_default(schema: JsonDict) -> None:
    _ = schema.pop("default", None)


class Section(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    reloadable: ClassVar[frozenset[str]] = frozenset()
    reloads_tables: ClassVar[bool] = False
    replaced: ClassVar[bool] = False
    kept: ClassVar[frozenset[str]] = frozenset()
    adapter_names_what_reloads: ClassVar[bool] = False


class TabledSection(Section):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)
    any_installed: ClassVar[bool] = False
    listing: ClassVar[str] = "adapters"

    def tables(self) -> dict[str, object]:
        return dict(self.model_extra or {})

    def named(self) -> dict[str, str]:
        return dict.fromkeys(cast("tuple[str, ...]", getattr(self, self.listing)), self.listing)

    @override
    def __repr_args__(self) -> Iterable[tuple[str | None, object]]:
        pairs = cast("Iterable[tuple[str | None, object]]", super().__repr_args__())
        return [pair for pair in pairs if pair[0] in type(self).model_fields]


SPEED_AS_AN_EFFECT = (
    '[channels.voice.effects.ffmpeg] chain = [{ effect = "loudness" }, { effect = "speed", factor = 1.2 }], '
    "in place of speed = 1.2"
)


class AdaptedSection(TabledSection):
    adapter: Annotated[str, Field(min_length=1)]

    def beside(self) -> tuple[str, ...]:
        return ()

    @override
    def named(self) -> dict[str, str]:
        chosen = {self.adapter: "adapter"}
        return chosen | dict.fromkeys(self.beside(), "fallback") | chosen


def _each_once(adapters: tuple[str, ...]) -> tuple[str, ...]:
    if len(set(adapters)) != len(adapters):
        message = "an adapter is listed twice"
        raise ValueError(message)
    return adapters


type Adapters = Annotated[tuple[Annotated[str, Field(min_length=1)], ...], AfterValidator(_each_once)]


REMOVED_SPEECH_SYNTHESIS_KEYS: dict[str, str] = {
    "gain": (
        "speech_synthesis.gain became channels.voice.gain, over a voice brought to -23 LUFS: start from 1, and 2 "
        "where it was 3"
    ),
    "speed": "speech_synthesis.speed became an effect of the voice's channel: " + SPEED_AS_AN_EFFECT,
}


REMOVED_ROOT_KEYS: dict[str, str] = {
    "post_processing": (
        "post_processing became the effects of the voice's channel: "
        + SPEED_AS_AN_EFFECT
        + '; [post_processing.compressor] becomes { effect = "compressor" } after it, with its keys but enabled'
    ),
    "cache_directory": "cache_directory moved to speech_synthesis.cache_directory, with the clips it keeps",
}


class SpeechSynthesisSettings(AdaptedSection):
    reloadable: ClassVar[frozenset[str]] = frozenset({"cache_directory"})
    reloads_tables: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=SPEECH_DEFAULT_ADAPTER, description=_shared(SPEECH_SCHEMA, "adapter")
    )
    cache_directory: Path = Field(
        default=user_cache_path(APP_NAME),
        description=_shared(SPEECH_SCHEMA, "cache_directory"),
        json_schema_extra={"default": "~/.cache/aican"},
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_SPEECH_SYNTHESIS_KEYS)


class SpeechRecognitionSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TRANSCRIBER_DEFAULT_ADAPTER, description=_shared(TRANSCRIBER_SCHEMA, "adapter")
    )


class VoiceActivitySettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=VOICE_DETECTOR_DEFAULT_ADAPTER, description=_shared(VOICE_DETECTOR_SCHEMA, "adapter")
    )
    volume_threshold: float = Field(
        default=500.0, description="The loudness below which a sound is never voice, whatever the detector scores."
    )
    longest: float = Field(
        default=30.0, description="Seconds after which an utterance is cut, even if the voice goes on."
    )
    shortest_voice: float = Field(
        default=0.3,
        description=(
            "Seconds of voice under which an utterance is dropped as noise; never above `barge_in`, since"
            " an interruption could then be dismissed as too short."
        ),
    )
    preroll: float = Field(
        default=0.3, description="Seconds of audio kept before the voice starts, so its first syllable is heard."
    )
    barge_in: float = Field(default=0.5, description="Seconds of voice that interrupt what the bridge plays.")
    barge_window: float = Field(default=1.0, description="Seconds within which that voice must add up to interrupt.")
    voice_lag: float = Field(
        default=0.2,
        description=(
            "Seconds by which the detector's score may come after the sound it scores: a loud sound counts as"
            " voice when a score reaches the probability within that time after it, so that the vowel of a short"
            " word, already over when the score rises, is not lost; 0 counts only a score on the sound itself."
        ),
    )

    @model_validator(mode="after")
    def _an_interruption_is_never_dismissed(self) -> Self:
        if self.shortest_voice > self.barge_in:
            message = "shortest_voice must not exceed barge_in"
            raise ValueError(message)
        return self


class EndOfTurnRuleSettings(Section):
    silence: NonNegativeFloat = Field(
        description=(
            "The silence, in seconds, after the end of your voice before your words reach the agent by this rule."
        )
    )
    turn_probability: Annotated[float, Field(ge=0.0, le=1.0)] | None = Field(
        default=None,
        description=(
            "The probability above which the turn detector must have judged your last sentence finished for this rule "
            "to hold; a sentence it did not judge, as with a detector that judges none, never reaches it. Without "
            "this key, any sentence does."
        ),
    )
    complete_text: bool = Field(
        default=False,
        description=(
            "Whether this rule holds only when the transcription of your last sentence ends as a whole one does: by a "
            "full stop, a question mark or an exclamation mark, and not by an ellipsis."
        ),
    )


class EndOfTurnSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TURN_DETECTOR_DEFAULT_ADAPTER, description=_shared(TURN_DETECTOR_SCHEMA, "adapter")
    )
    silence: float = Field(
        default=0.8,
        description="The silence, in seconds, that ends a sentence, and the fallback of a detector that judges sooner.",
    )
    settle: float = Field(
        default=1.2,
        description=(
            "The silence after the end of your voice before your words reach the agent with their "
            "acknowledgement; speaking again within it holds them back and joins the next words to them, "
            "so a pause mid-thought is neither answered nor sent in pieces. Every reply comes that much "
            "later. It is the default rule of the end of your turn: it decides whenever `rules` does not."
        ),
    )
    rules: tuple[EndOfTurnRuleSettings, ...] = Field(
        default=(),
        description=(
            "The rules tried before `settle`, in order, each a [[end_of_turn.rules]] table with its own silence and "
            "what must hold for it. They only choose how long your words are held back once transcribed."
        ),
    )
    combine: Literal["first_wins", "all_agree"] = Field(
        default="first_wins",
        description=(
            "How the rules decide together. `first_wins`: the first one that holds gives its silence. `all_agree`: "
            "once they all hold, the longest of their silences. When none decides, `settle` does."
        ),
    )


REMOVED_HOLD_MUSIC_KEYS: dict[str, str] = {
    "volume": "hold_music.volume moved to channels.hold_music.gain, the gain of the hold music's channel",
}


Mode = Literal["shuffled", "in_order"]

MODE_DESCRIPTION: Final = (
    "How the tracks of the source are read: `shuffled`, in an order drawn again at each pass, whose first track is "
    "never the last of the pass before, or `in_order`. A live stream ignores it."
)
REPEAT_DESCRIPTION: Final = "Whether a new pass starts once every track has played. A live stream ignores it."


class StartupMusicSettings(AdaptedSection):
    any_installed: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="none",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`, of the music played while the speech server is still loading. Its settings sit "
            "in the table named after it, `[hold_music.startup.<adapter>]`. Pick a sound unlike the hold music, so "
            "that a slow start is not mistaken for the assistant at work. It plays on the hold music's channel, with "
            "the fades of the hold music, after the recorded notice that the voice is starting, and stops once the "
            "voice is ready. A change needs a restart."
        ),
    )
    mode: Mode = Field(default="shuffled", description=MODE_DESCRIPTION)
    repeat: bool = Field(default=True, description=REPEAT_DESCRIPTION)


class HoldMusicSettings(AdaptedSection):
    any_installed: ClassVar[bool] = True
    replaced: ClassVar[bool] = True
    kept: ClassVar[frozenset[str]] = frozenset({"startup"})
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="playlist",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`, of the music played while you wait for a reply. Its settings sit in the table "
            "named after it, `[hold_music.<adapter>]`; the tables of other adapters may stay beside it, unused. The "
            "audio is read as it plays, and each hold starts at the next track; a change of this section is taken by "
            "the next hold."
        ),
    )
    mode: Mode = Field(default="shuffled", description=MODE_DESCRIPTION)
    repeat: bool = Field(default=True, description=REPEAT_DESCRIPTION)
    delay: NonNegativeFloat = Field(
        default=0.0,
        description=(
            "How long after the agent starts working, or after the end of its voice, the music starts, in seconds."
        ),
    )
    fade_in: NonNegativeFloat = Field(default=1.0, description="Seconds the music takes to rise.")
    fade_out: NonNegativeFloat = Field(
        default=0.3,
        description=(
            "Seconds the music takes to fall; the fall plays before a reply's voice and delays it by as much."
        ),
    )
    startup: StartupMusicSettings = Field(
        default=StartupMusicSettings(),
        description="The music played while the speech server is still loading, with its own adapter.",
        json_schema_extra=_without_default,
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_HOLD_MUSIC_KEYS)


class ListeningSettings(AdaptedSection):
    any_installed: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="none",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`, of what you ask by voice to listen to, as a playlist by its name. Its settings sit "
            "in the table named after it, `[listening.<adapter>]`; the tables of other adapters may stay beside it, "
            "unused. An adapter that opens no source leaves what you ask to the source of the hold music, so that a "
            "library is named once. A change needs a restart."
        ),
    )
    mode: Mode = Field(default="in_order", description=MODE_DESCRIPTION)
    repeat: bool = Field(default=False, description=REPEAT_DESCRIPTION)


class PlayerSettings(AdaptedSection):
    any_installed: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="builtin",
        description=(
            "Name of the player adapter, as its package registers it in the entry point group `aican.players`, of the "
            "hold music and of what you ask to listen to. Its settings sit in the table named after it, "
            "`[player.<adapter>]`. A change needs a restart."
        ),
    )


REMOVED_TOOL_SOUND_KEYS: dict[str, str] = {
    key: f"tool_sound.{key} moved to ducking.{key}, which every sound below the voice shares"
    for key in ("lowered", "drop", "fade", "quiet", "rise")
}


class DuckingSettings(Section):
    reloadable: ClassVar[frozenset[str]] = frozenset({"lowered", "drop", "fade", "quiet", "rise"})
    lowered: Annotated[float, Field(ge=0.0, lt=1.0)] = Field(
        default=0.3,
        description=(
            "The level, from 0 to below 1, that a sound drops to as soon as a sound of a higher priority "
            "plays or you speak."
        ),
    )
    drop: PositiveFloat = Field(default=0.15, description="The seconds the drop takes.")
    fade: PositiveFloat = Field(
        default=5.0,
        description="The seconds it then takes to fade from that level to nothing while the higher sound lasts.",
    )
    quiet: NonNegativeFloat = Field(default=0.5, description="The seconds of quiet before it comes back.")
    rise: PositiveFloat = Field(default=1.5, description="The seconds it takes to rise from nothing to its full level.")


Pausing = Literal["passes", "waits", "goes_on_unheard"]


class EffectsSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=EFFECT_DEFAULT_ADAPTER, description=_shared(EFFECT_SCHEMA, "adapter")
    )


class ChannelSettings(Section):
    reloadable: ClassVar[frozenset[str]] = frozenset({"gain", "during_pause", "effects"})
    gain: NonNegativeFloat = Field(
        description=(
            "The linear gain applied to everything on the channel, after its own loudness and before the mix: 1 "
            "leaves it as it is, 0.5 halves it, 0 silences it."
        ),
    )
    during_pause: Pausing = Field(
        description=(
            "What the channel does while listening is paused: `passes` plays on, `waits` stops where it is and "
            "plays on from there once listening resumes, `goes_on_unheard` moves on without being heard."
        ),
    )
    effects: EffectsSettings = Field(
        default=EffectsSettings(),
        description=(
            "The effects everything on the channel goes through before the mix, none by default. Those of the voice "
            "are applied live to the replies, and once to the acknowledgements and announcements kept, which a "
            "change voices again; by default, its loudness is normalized, and a list given here takes the place of "
            "the default one."
        ),
        json_schema_extra=_without_default,
    )


class VoiceChannelSettings(ChannelSettings):
    reloadable: ClassVar[frozenset[str]] = frozenset({"gain", "during_pause", "step", "ceiling", "floor", "effects"})
    step: PositiveFloat = Field(
        description=(
            "The decibels each spoken order to speak louder or softer moves the voice by, from the gain set here."
        ),
    )
    ceiling: NonNegativeFloat = Field(
        description=(
            "The most decibels above the gain set here that spoken orders may raise the voice to; an order past "
            "it is refused and the voice stays. What was asked is kept in memory only, until the bridge stops."
        ),
    )
    floor: NonPositiveFloat = Field(
        description=(
            "The most decibels below the gain set here, as a negative number, that spoken orders may lower the "
            "voice to; an order past it is refused and the voice stays."
        ),
    )


VOICE_EFFECTS: dict[str, object] = {EFFECT_DEFAULT_ADAPTER: {"chain": [{"effect": "loudness"}]}}

CHANNEL_DEFAULTS: dict[str, dict[str, object]] = {
    "voice": {
        "gain": 1.0,
        "during_pause": "waits",
        "step": 3.0,
        "ceiling": 6.0,
        "floor": -12.0,
        "effects": VOICE_EFFECTS,
    },
    "alarm": {"gain": 1.0, "during_pause": "passes"},
    "notification": {"gain": 1.0, "during_pause": "waits"},
    "clip": {"gain": 1.0, "during_pause": "waits"},
    "programs": {"gain": 1.0, "during_pause": "waits"},
    "hold_music": {"gain": 0.3, "during_pause": "goes_on_unheard"},
}


def _with_channel_defaults(data: object) -> object:
    if not isinstance(data, dict):
        return data
    given = cast("dict[str, object]", data)
    filled = {
        name: {**defaults, **cast("dict[str, object]", given[name])}
        for name, defaults in CHANNEL_DEFAULTS.items()
        if isinstance(given.get(name), dict)
    }
    return {**given, **filled}


def _default_channel(name: str) -> ChannelSettings:
    return ChannelSettings.model_validate(CHANNEL_DEFAULTS[name])


class ChannelsSettings(Section):
    reloadable: ClassVar[frozenset[str]] = frozenset(CHANNEL_DEFAULTS)
    voice: VoiceChannelSettings = Field(
        default=VoiceChannelSettings.model_validate(CHANNEL_DEFAULTS["voice"]),
        description=(
            "The voice: the speaker's and the assistant's, the acknowledgements, the announcements and the "
            "notifications said; it waits during a pause by default."
        ),
    )
    alarm: ChannelSettings = Field(
        default=_default_channel("alarm"),
        description="An alarm, such as a timer that rings, below the voice only; it passes a pause by default.",
    )
    notification: ChannelSettings = Field(
        default=_default_channel("notification"),
        description="A notification's sound, below the voice and an alarm; it waits during a pause by default.",
    )
    clip: ChannelSettings = Field(
        default=_default_channel("clip"),
        description="What the agent's `play` tool plays, below the notifications; it waits during a pause by default.",
    )
    programs: ChannelSettings = Field(
        default=_default_channel("programs"),
        description=("The sound of your own programs, below the clips; it waits during a pause by default."),
    )
    hold_music: ChannelSettings = Field(
        default=_default_channel("hold_music"),
        description=(
            "The hold and startup music, below everything else, at 0.3 by default; it goes on unheard during a "
            "pause by default."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _each_channel_keeps_its_defaults(cls, data: object) -> object:
        return _with_channel_defaults(data)


class ToolSoundSettings(AdaptedSection):
    reloadable: ClassVar[frozenset[str]] = frozenset({"held"})
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TOOL_SOUND_DEFAULT_ADAPTER, description=_shared(TOOL_SOUND_SCHEMA, "adapter")
    )
    held: PositiveFloat = Field(default=TOOL_SOUND_HELD, description=_shared(TOOL_SOUND_SCHEMA, "held"))

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_TOOL_SOUND_KEYS)


def _capability(name: str) -> str:
    known = {each.name for each in fields(Capabilities)}
    if name not in known:
        message = f"{name} is not a capability of a transport; they are {', '.join(sorted(known))}"
        raise ValueError(message)
    return name


class TransportTable(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    listened: frozenset[str] = Field(default=frozenset(), description=LISTENED)
    reference_delay: NonNegativeFloat = Field(default=DEFAULT_REFERENCE_DELAY, description=REFERENCE_DELAY)


class TransportSettings(AdaptedSection):
    reloadable_in_table: ClassVar[frozenset[str]] = frozenset({"reference_delay"})
    adapter: Annotated[str, Field(min_length=1)] = Field(description=_shared(TRANSPORT_SCHEMA, "adapter"))
    allowed: Adapters = Field(description=_shared(TRANSPORT_SCHEMA, "allowed"))
    distrusted: frozenset[Annotated[str, AfterValidator(_capability)]] = Field(
        default=frozenset(),
        description=(
            "Capabilities the adapter declares and the bridge does not trust, such as `cancels_echo`: "
            "the bridge then does that work itself, as for an adapter that lacks the capability."
        ),
        json_schema_extra=_without_default,
    )

    @model_validator(mode="before")
    @classmethod
    def _only_the_adapter_chosen_unless_listed(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        given = cast("dict[str, object]", data)
        if "allowed" in given:
            return given
        return {**given, "allowed": [given["adapter"]] if "adapter" in given else []}

    @model_validator(mode="after")
    def _the_adapter_chosen_is_allowed(self) -> Self:
        chosen = self.adapter
        if chosen not in self.allowed:
            message = f"{chosen} is not among the transports allowed, {', '.join(self.allowed)}"
            raise ValueError(message)
        return self

    @override
    def named(self) -> dict[str, str]:
        chosen = {self.adapter: "adapter"}
        return chosen | dict.fromkeys(self.allowed, "allowed") | chosen

    def chosen_table(self) -> TransportTable:
        return TransportTable.model_validate(self.tables().get(self.adapter, {}))


class StandbySettings(Section):
    replaced: ClassVar[bool] = True
    after: PositiveFloat = Field(
        default=600.0,
        description=(
            "Seconds the bridge stays awake once nobody is in the call and no work is running, before it goes to "
            "sleep, which frees the processor, the graphics card and the memory; someone who comes back within them "
            "finds it as it was. With the microphone and speakers of this machine, the seconds without a word."
        ),
    )


class LocalControlSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=LOCAL_CONTROL_DEFAULT_ADAPTER, description=_shared(LOCAL_CONTROL_SCHEMA, "adapter")
    )
    notifications: Annotated[dict[str, PositiveFloat], Field(min_length=1)] = Field(
        default={"timer": 60.0, "task": 600.0}, description=_shared(LOCAL_CONTROL_SCHEMA, "notifications")
    )
    uninterruptible: frozenset[str] = Field(
        default=frozenset(), description=_shared(LOCAL_CONTROL_SCHEMA, "uninterruptible")
    )
    uninterruptible_for: PositiveFloat = Field(
        default=DEFAULT_UNINTERRUPTIBLE_FOR, description=_shared(LOCAL_CONTROL_SCHEMA, "uninterruptible_for")
    )

    @model_validator(mode="after")
    def _only_a_kind_of_notification_is_uninterruptible(self) -> Self:
        unknown = sorted(self.uninterruptible - self.notifications.keys())
        if unknown:
            message = f"uninterruptible names {', '.join(unknown)}, which notifications does not"
            raise ValueError(message)
        return self


class ToolWatchSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TOOL_WATCH_DEFAULT_ADAPTER, description=_shared(TOOL_WATCH_SCHEMA, "adapter")
    )


class GrammarSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=GRAMMAR_DEFAULT_ADAPTER, description=_shared(GRAMMAR_SCHEMA, "adapter")
    )
    closeness: Annotated[float, Field(ge=0.0, le=1.0)] = Field(
        default=0.82,
        description=(
            "How close, from 0 to 1, words the grammar does not recognise must be to a sentence of an order, "
            "with the same number of words, for the bridge to take them for that order: the lower of the "
            "likeness of their letters and the mean likeness of their words, side by side. Only an order the "
            "bridge can undo, such as a pause, and a change of the voice's level are taken so; never a stop, a "
            "quit or a resume. 0.82 takes « mais la musique en pose » for « mets la musique en pause » (0.83) "
            "and none of ten thousand sentences of conversation; 0.80 already took « met le lecteur en pause » "
            "for the alarm. 1 keeps the exact words only. A reload applies it from the next sentence."
        ),
    )


REMOVED_CLIP_KEYS: dict[str, str] = {
    "volume": "clips.volume moved to channels.clip.gain, the gain of the clips' channel",
    "largest": "clips.largest is gone: a clip is streamed, whatever its size",
    "longest": "clips.longest is gone: a clip is streamed, whatever its length",
}


CLIPS_SOURCE: dict[str, object] = {
    "adapter": "folder",
    "folder": {"directories": [str(user_state_path(APP_NAME) / "clips")]},
}


class ClipsSourceSettings(AdaptedSection):
    any_installed: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="folder",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`. Its settings sit in the table named after it, `[clips.source.<adapter>]`. "
            "A change needs a restart."
        ),
    )


class ClipsSettings(Section):
    source: ClipsSourceSettings = Field(
        default_factory=lambda: ClipsSourceSettings.model_validate(CLIPS_SOURCE),
        description=(
            "Where the agent's `play` tool reads audio files, through an audio source adapter that finds a "
            "file by its path: the tool's description tells the agent where a file must be."
        ),
        json_schema_extra={"default": {"adapter": "folder", "folder": {"directories": ["~/.local/state/aican/clips"]}}},
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_CLIP_KEYS)


class AssistantSettings(AdaptedSection):
    adapter_names_what_reloads: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=ASSISTANT_DEFAULT_ADAPTER, description=_shared(ASSISTANT_SCHEMA, "adapter")
    )


class AgentOutputSettings(TabledSection):
    any_installed: ClassVar[bool] = True
    adapters: Adapters = Field(
        default=AGENT_OUTPUT_DEFAULT_ADAPTERS, description=_shared(AGENT_OUTPUT_SCHEMA, "adapters")
    )
    history: bool = Field(default=AGENT_OUTPUT_DEFAULT_HISTORY, description=_shared(AGENT_OUTPUT_SCHEMA, "history"))
    retention: PositiveInt = Field(
        default=AGENT_OUTPUT_DEFAULT_RETENTION, description=_shared(AGENT_OUTPUT_SCHEMA, "retention")
    )


class UnderstandingSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=ENCODER_DEFAULT_ADAPTER, description=_shared(ENCODER_SCHEMA, "adapter")
    )
    threshold: float = Field(
        default=0.6,
        description=(
            "The cosine similarity to its closest example a sentence needs to take a route; the presence, "
            "explain and idea_coming routes ask 0.7, the thanks and leave_it routes 0.75, the end route 0.78, "
            "the compliment route 0.8 and the stop route 0.75, or 0.94 in French, set in each language's pack; "
            "a sentence closest to the stop route but below its threshold takes no route. 0.94 stops on the "
            "short stops of the log, which score 0.96 to 1.00, and not on the words it took for a stop, which "
            "score up to 0.91. 0.6 sits above the 0.5 to 0.65 that MiniLM gives two unrelated sentences."
        ),
    )
    end_least_words: int = Field(
        default=2,
        ge=1,
        description=(
            "The fewest words a sentence needs to take the end route, a word being a run between spaces that "
            "holds a letter or a digit; a shorter one close to it goes on as words of no route. 2 by default: "
            "the speech recognizer made single words such as « Bye. » out of noise, and the router took each of "
            "them for a "
            "goodbye. A reload applies it from the next sentence."
        ),
    )
    end_least_confidence: float = Field(
        default=-0.8,
        le=0.0,
        description=(
            "The lowest confidence of the speech recognizer, such as the mean log probability of what it heard, "
            "at which a sentence may take the end route; a less certain one close to it goes on "
            "as words of no route, and a recognizer that gives no confidence leaves every sentence to the other "
            "rules. -0.8 by default: the speech recognizer heard « Au revoir. » at -1.03 in a voice that was not the "
            "speaker's, "
            "where the goodbyes the speaker really said held -0.71 to -0.18. A reload applies it from the next "
            "sentence."
        ),
    )
    answered_most_words: int = Field(
        default=5,
        ge=1,
        description=(
            "The most words that words of a route whose acknowledgement answers them, presence, thanks and "
            "compliment, may hold to be answered by it alone: the acknowledgement then cancels the agent's turn "
            "when it plays first. Longer words reach the agent as any others, with nothing cancelled. A word is "
            "a run of characters between spaces that holds a letter or a digit. 5 keeps « Claude, est-ce que tu "
            "m'entends ? » and « Oui, parfait, très bien, merci. » and lets through, from 6 words, complaints "
            "such as « Tu ne fais que me remercier. », which the router takes for thanks."
        ),
    )


REMOVED_TOOL_CALLS_KEYS: dict[str, str] = {
    "adapter": "tool_calls.adapter became tool_calls.adapters, the list of those that run your tools' commands"
}


class ToolCallsSettings(TabledSection):
    any_installed: ClassVar[bool] = True
    replaced: ClassVar[bool] = True
    adapters: Adapters = Field(default=TOOL_CALL_DEFAULT_ADAPTERS, description=_shared(TOOL_CALL_SCHEMA, "adapters"))

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_TOOL_CALLS_KEYS)


class ToolLaunchSettings(TabledSection):
    any_installed: ClassVar[bool] = True
    adapters: Adapters = Field(
        default=TOOL_LAUNCH_DEFAULT_ADAPTERS, description=_shared(TOOL_LAUNCH_SCHEMA, "adapters")
    )


class ToolServerSettings(AdaptedSection):
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TOOL_SERVER_DEFAULT_ADAPTER, description=_shared(TOOL_SERVER_SCHEMA, "adapter")
    )


REMOVED_ACKNOWLEDGEMENT_KEYS: dict[str, str] = {
    "most_words": "acknowledgement.most_words is gone: a written sentence is said whatever its length",
    "wait": "acknowledgement.wait moved to acknowledgement.claude_code.wait",
    "routed": "acknowledgement.routed moved to acknowledgement.claude_code.routed",
}


class AcknowledgementSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=ACKNOWLEDGEMENT_DEFAULT_ADAPTER, description=_shared(ACKNOWLEDGEMENT_SCHEMA, "adapter")
    )
    fallback: Annotated[str, Field(min_length=1)] = Field(
        default=ACKNOWLEDGEMENT_DEFAULT_FALLBACK, description=_shared(ACKNOWLEDGEMENT_SCHEMA, "fallback")
    )

    @override
    def beside(self) -> tuple[str, ...]:
        return (self.fallback,)

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_ACKNOWLEDGEMENT_KEYS)


class TelemetrySettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TELEMETRY_DEFAULT_ADAPTER, description=_shared(TELEMETRY_SCHEMA, "adapter")
    )


class RecordingSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=RECORDING_DEFAULT_ADAPTER, description=_shared(RECORDING_SCHEMA, "adapter")
    )
    retention: Retention = Field(default=DEFAULT_RETENTION, description=_shared(RECORDING_SCHEMA, "retention"))
    silence: PositiveFloat = Field(default=DEFAULT_SILENCE, description=_shared(RECORDING_SCHEMA, "silence"))
    longest: PositiveFloat = Field(default=DEFAULT_LONGEST, description=_shared(RECORDING_SCHEMA, "longest"))
    patience: PositiveFloat = Field(default=DEFAULT_PATIENCE, description=_shared(RECORDING_SCHEMA, "patience"))
    jitter: NonNegativeFloat = Field(default=DEFAULT_JITTER, description=_shared(RECORDING_SCHEMA, "jitter"))


REMOVED_FOLLOWING_KEYS: dict[str, str] = {
    "adapter": (
        "input_processing.follow.adapter is gone: the adapter that estimates the delay names it in its own table, "
        "as delay_estimator in [input_processing.livekit]"
    ),
}


class DelayFollowingSettings(Section):
    every: PositiveFloat = Field(default=0.25, description="The seconds between two estimates of the delay.")
    window: PositiveFloat = Field(
        default=1.0, description="The seconds of what was heard last that each estimate correlates."
    )
    longest: PositiveFloat = Field(
        default=2.0, description="The longest delay of the echo searched, in seconds, from what was played."
    )
    strength: Annotated[float, Field(gt=0.0, le=1.0)] = Field(
        default=0.15, description="The height of the correlation's peak from which an estimate is trusted."
    )
    agreement: NonNegativeFloat = Field(
        default=0.05,
        description=(
            "The seconds within which two trusted estimates in a row agree, and the delay followed moves only "
            "when they differ from it by more."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_FOLLOWING_KEYS)


class InputProcessingSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=INPUT_PROCESSOR_DEFAULT_ADAPTER, description=_shared(INPUT_PROCESSOR_SCHEMA, "adapter")
    )
    follow: DelayFollowingSettings = Field(
        default=DelayFollowingSettings(),
        description=_shared(INPUT_PROCESSOR_SCHEMA, "follow"),
        json_schema_extra=_without_default,
    )
    jitter: NonNegativeFloat = Field(default=0.06, description=_shared(INPUT_PROCESSOR_SCHEMA, "jitter"))


class MasterSettings(Section):
    reloadable: ClassVar[frozenset[str]] = frozenset({"ceiling"})
    ceiling: Annotated[float, Field(ge=-2.0, le=-1.0)] = Field(
        default=-1.5,
        description=(
            "The true peak, in dBTP from -2 to -1, that a limiter holds everything the bridge plays under, once the "
            "channels are summed: the room the encoding of the call needs. A sound below it keeps its level."
        ),
    )


type Alias = Annotated[str, Field(pattern=r"^\w[\w -]*$", max_length=64)]
ToolChannel = Literal["programs", "alarm", "notification"]


class OrderSettings(Section):
    command: Annotated[str, Field(min_length=1)] = Field(
        description="The tool's command that runs the order, as in the command sheet."
    )
    scale: PositiveFloat | None = Field(
        default=None,
        description=(
            "What the value heard, from 0 to 100 for a volume, is multiplied by before the command is given it: "
            "`1.0` for a command that takes a percentage. Without it, as the standard says."
        ),
    )


def _order(value: object) -> object:
    return {"command": value} if isinstance(value, str) else value


type DeclaredOrder = Annotated[OrderSettings, BeforeValidator(_order, json_schema_input_type=str | OrderSettings)]


class ToolSettings(Section):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)
    reloadable: ClassVar[frozenset[str]] = frozenset({"auto", "undo"})

    alias: Alias = Field(
        description=(
            "The name you say: letters, digits, underscores, spaces and hyphens, starting with no space "
            "or hyphen, at most 64 characters, naming one tool whatever its case."
        )
    )
    command: str | None = Field(default=None, description="The tool's program, found on the `PATH`.")
    auto: dict[Annotated[str, Field(min_length=1)], bool] = Field(
        default_factory=dict,
        description=(
            "Whether the bridge runs an accepted command by itself when you say it, `true`, or leaves it to the "
            "assistant as your words, `false`, keyed by its name in the command sheet, such as "
            '`"org.example.Player.Quit" = true`; a command left out keeps the default of the standard the '
            "tool follows, and a command that reads a value goes through the assistant even set to `true`."
        ),
    )
    undo: dict[Annotated[str, Field(min_length=1)], Annotated[str, Field(min_length=1)]] = Field(
        default_factory=dict,
        description=(
            "The command that undoes another, both named as in the command sheet, such as "
            '`"org.example.Light.On" = "org.example.Light.Off"`, for a command that the standard the tool follows '
            "does not say how to undo; both take no value, and the bridge runs the one that undoes only when `auto` "
            "or its standard lets it run by itself."
        ),
    )
    orders: dict[Annotated[str, Field(min_length=1)], DeclaredOrder] = Field(
        default_factory=dict,
        description=(
            "The orders of a standard that a tool of no standard also takes, such as a pause or the volume: the "
            "command of the standard, such as `org.example.Player.Pause`, and the tool's command that "
            "does the same. The order is then heard in the same sentences; the command still needs `auto`."
        ),
    )
    channel: ToolChannel = Field(
        default="programs",
        description=(
            "The channel of the mix the tool's sound plays on: `programs`, the default, `alarm` or `notification`. "
            "Its launches are told the output of that channel, and only the tools declared on the alarm or the "
            "notification channel are pointed at theirs; the bridge, not the tool, sets the channel's priority."
        ),
    )

    def read_by_sources(self) -> dict[str, object]:
        return dict(self.model_extra or {})

    @model_validator(mode="after")
    def _a_tool_is_reached_some_way(self) -> Self:
        if self.command is None and not self.read_by_sources():
            message = f"tool {self.alias!r} needs a command, or a key that says how it is reached"
            raise ValueError(message)
        return self


def _each_alias_names_one_tool(tools: tuple[ToolSettings, ...]) -> tuple[ToolSettings, ...]:
    aliases = [tool.alias.casefold() for tool in tools]
    if len(set(aliases)) != len(aliases):
        message = "two tools share an alias"
        raise ValueError(message)
    return tools


type Tools = Annotated[tuple[ToolSettings, ...], AfterValidator(_each_alias_names_one_tool)]


class CommandSheetsSettings(TabledSection):
    any_installed: ClassVar[bool] = True
    listing: ClassVar[str] = "sources"
    directory: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        default=user_data_path(APP_NAME) / "sheets",
        description=(
            "Where one sheet per accepted tool is written, `<alias>.json`, beside "
            "`authorizations.state.json`, the choices of the terminal's authorization."
        ),
        json_schema_extra={"default": "~/.local/share/aican/sheets"},
    )
    sources: Adapters = Field(
        default=TOOL_DESCRIPTION_DEFAULT_SOURCES, description=_shared(TOOL_DESCRIPTION_SCHEMA, "sources")
    )


class Settings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="AICAN_", env_nested_delimiter="__", extra="forbid", frozen=True
    )
    reloadable: ClassVar[frozenset[str]] = frozenset(
        {
            "voice_activity",
            "end_of_turn",
            "speech_recognition",
            "acknowledgement",
            "input_processing",
            "transport",
            "hold_music",
            "tool_sound",
            "local_control",
            "tool_watch",
            "tool_calls",
            "grammar",
            "ducking",
            "channels",
            "master",
            "understanding",
            "assistant",
            "speech_synthesis",
            "clips",
            "logging",
            "log_retention",
            "telemetry",
            "recording",
            "hang_after",
            "standby",
        }
    )

    language: Language = Field(
        default=DEFAULT_LANGUAGE,
        description=(
            "The language the speech recognizer transcribes, the default voice, the greeting, the acknowledgements and "
            "the default instructions."
        ),
    )
    transport: TransportSettings = Field(description="What carries the voice between you and the bridge.")
    standby: StandbySettings = Field(
        default=StandbySettings(),
        description="When the bridge goes to sleep.",
        json_schema_extra=_without_default,
    )
    speech_synthesis: SpeechSynthesisSettings = Field(
        default=SpeechSynthesisSettings(), description="What voices the replies.", json_schema_extra=_without_default
    )
    input_processing: InputProcessingSettings = Field(
        default=InputProcessingSettings(),
        description=(
            "What processes the sound heard before voice detection, handed what the bridge played as its "
            "reference. The recording keeps the sound as it was heard."
        ),
        json_schema_extra=_without_default,
    )
    speech_recognition: SpeechRecognitionSettings = Field(
        default=SpeechRecognitionSettings(),
        description="What transcribes your sentences.",
        json_schema_extra=_without_default,
    )
    voice_activity: VoiceActivitySettings = Field(
        default=VoiceActivitySettings(),
        description=(
            "What tells voice from noise, and the thresholds and durations of voice detection, whatever the detector."
        ),
        json_schema_extra=_without_default,
    )
    end_of_turn: EndOfTurnSettings = Field(
        default=EndOfTurnSettings(),
        description="What ends a sentence, through the adapter it names.",
        json_schema_extra=_without_default,
    )
    hold_music: HoldMusicSettings = Field(
        default=HoldMusicSettings(),
        description="The music played while you wait for a reply.",
        json_schema_extra=_without_default,
    )
    listening: ListeningSettings = Field(
        default=ListeningSettings(),
        description="What you ask by voice to listen to, in place of the hold music until it stops.",
        json_schema_extra=_without_default,
    )
    player: PlayerSettings = Field(
        default=PlayerSettings(),
        description="What plays the hold music and what you ask to listen to.",
        json_schema_extra=_without_default,
    )
    clips: ClipsSettings = Field(
        default=ClipsSettings(),
        description="The audio files the agent's `play` tool plays.",
        json_schema_extra=_without_default,
    )
    tool_sound: ToolSoundSettings = Field(
        default=ToolSoundSettings(),
        description="What brings the sound of your own programs into the call, through the adapter it names.",
        json_schema_extra=_without_default,
    )
    ducking: DuckingSettings = Field(
        default=DuckingSettings(),
        description=(
            "How every sound below the voice goes down while a sound of a higher priority plays or you "
            "speak, and comes back up: a clip asked, the sound of your programs and the hold music."
        ),
        json_schema_extra=_without_default,
    )
    channels: ChannelsSettings = Field(
        default=ChannelsSettings(),
        description=(
            "The channels of the mix, each with its own section: `voice`, the speaker's and the assistant's, the "
            "acknowledgements, the announcements and the notifications said; `alarm`; `notification`; `clip`, "
            "what the agent's `play` tool plays; `programs`, the sound of your own programs; `hold_music`, the hold "
            "and startup music. Their priorities are the bridge's, in that order."
        ),
        json_schema_extra=_without_default,
    )
    master: MasterSettings = Field(
        default=MasterSettings(),
        description="What the sum of the channels goes through before it is played.",
        json_schema_extra=_without_default,
    )
    local_control: LocalControlSettings = Field(
        default=LocalControlSettings(),
        description="How your own programs cut the bridge off, have it say a notification or resume the conversation.",
        json_schema_extra=_without_default,
    )
    tool_watch: ToolWatchSettings = Field(
        default=ToolWatchSettings(),
        description="What tells which of your tools run, for the orders that name none.",
        json_schema_extra=_without_default,
    )
    tool_calls: ToolCallsSettings = Field(
        default=ToolCallsSettings(),
        description="What carries your direct orders to your tools.",
        json_schema_extra=_without_default,
    )
    tool_launch: ToolLaunchSettings = Field(
        default=ToolLaunchSettings(),
        description="What starts the applications of your tools.",
        json_schema_extra=_without_default,
    )
    tool_server: ToolServerSettings = Field(
        default=ToolServerSettings(),
        description="What presents the commands of your accepted tools to the assistant.",
        json_schema_extra=_without_default,
    )
    grammar: GrammarSettings = Field(
        default=GrammarSettings(),
        description="What recognises the words of an order to your tools.",
        json_schema_extra=_without_default,
    )
    understanding: UnderstandingSettings = Field(
        default=UnderstandingSettings(),
        description="What routes the acknowledgements and detects a stop by meaning.",
        json_schema_extra=_without_default,
    )
    acknowledgement: AcknowledgementSettings = Field(
        default=AcknowledgementSettings(),
        description=(
            "What says the short acknowledgement after your words, through the adapter it names, and the one it "
            "falls back on."
        ),
        json_schema_extra=_without_default,
    )
    assistant: AssistantSettings = Field(
        default=AssistantSettings(),
        description="The assistant the bridge talks to.",
        json_schema_extra=_without_default,
    )
    agent_output: AgentOutputSettings = Field(
        default=AgentOutputSettings(),
        description=(
            "Where what the agent says and does is kept and sent: a history on this machine, off by default, and "
            "the outputs you name, none by default."
        ),
        json_schema_extra=_without_default,
    )
    log_file: Path = Field(
        default=DEFAULT_LOG_FILE,
        description="The bridge's log, rotated at midnight into a compressed `aican.log.YYYY-MM-DD.gz`.",
        json_schema_extra={"default": "~/.local/state/aican/log/aican.log"},
    )
    log_retention: Retention = Field(
        default=30,
        description=(
            "How many days of the log are kept, the oldest compressed day being deleted at each rotation;"
            ' `"forever"` deletes none.'
        ),
    )
    logging: dict[str, JsonValue] | None = Field(
        default=None,
        description=(
            "Where the bridge's log goes, its levels and its format, in the standard library's "
            "`dictConfig` schema. Without it, the log goes to stderr and to `log_file`."
        ),
    )
    telemetry: TelemetrySettings = Field(
        default=TelemetrySettings(),
        description="What records the traces, metrics and events.",
        json_schema_extra=_without_default,
    )
    recording: RecordingSettings = Field(
        default=RecordingSettings(),
        description=(
            "What keeps the audio the bridge hears and plays, through the adapter it names. Never sent to the "
            "telemetry nor to the error reporter."
        ),
        json_schema_extra=_without_default,
    )
    confirm_end_within: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds the bridge waits for your yes once it has asked, after a goodbye, whether to end the session: "
            "only a yes said in time ends it, and anything else keeps the session going. A change needs a restart."
        ),
    )
    hang_after: PositiveFloat = Field(
        default=30.0,
        description=(
            "Seconds the bridge's event loop may stay frozen before the stack of every thread is written "
            "to the `.crash` file; logged as a warning if the bridge resumes."
        ),
    )
    drain_after: PositiveFloat = Field(
        default=30.0,
        description=(
            "Seconds an adapter replaced by a reload, once nothing holds it any more, may go on with the calls under "
            "way before they are cut and it is closed, with a warning naming its port. A change needs a restart."
        ),
    )
    tools: Tools = Field(
        default=(),
        description=(
            "Your tools, each a `[[tools]]` table with its `alias` and at least one way to reach it: "
            "`command`, or the keys a source of the command sheets reads."
        ),
    )
    command_sheets: CommandSheetsSettings = Field(
        default=CommandSheetsSettings(),
        description="Where and how the command sheets of your tools are drawn up.",
        json_schema_extra=_without_default,
    )

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def default_config_file() -> Path:
    return user_config_path(APP_NAME) / "config.toml"


def history_directory() -> Path:
    return user_state_path(APP_NAME) / "history"


def unit_file(name: str) -> Path:
    return user_config_path("systemd") / "user" / name


def read_config(config_file: Path) -> dict[str, object]:
    return tomllib.loads(config_file.read_text(encoding="utf-8")) if config_file.exists() else {}
