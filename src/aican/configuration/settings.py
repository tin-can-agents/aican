import tomllib
from dataclasses import fields
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Literal, Self, cast, override

from aican_acknowledgement.settings import DEFAULT_ADAPTER as ACKNOWLEDGEMENT_DEFAULT_ADAPTER
from aican_acknowledgement.settings import DEFAULT_FALLBACK as ACKNOWLEDGEMENT_DEFAULT_FALLBACK
from aican_acknowledgement.settings import SCHEMA as ACKNOWLEDGEMENT_SCHEMA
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
from aican_tool_call.settings import DEFAULT_ADAPTER as TOOL_CALL_DEFAULT_ADAPTER
from aican_tool_call.settings import SCHEMA as TOOL_CALL_SCHEMA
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
        description="The silence, in seconds, after the end of your voice before your words reach Claude by this rule."
    )
    turn_probability: Annotated[float, Field(ge=0.0, le=1.0)] | None = Field(
        default=None,
        description=(
            "The probability above which the turn detector must have judged your last sentence finished for this rule "
            "to hold; a sentence it did not judge, as with `silence`, never reaches it. Without this key, any sentence "
            "does."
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
            "The silence after the end of your voice before your words reach Claude with their "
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
    "source": (
        "hold_music.source is gone: its adapter is hold_music.adapter and its settings are in "
        "[hold_music.<adapter>], such as [hold_music.folder] with directories = [...]; "
        '`adapter = "none"` plays no music'
    ),
    "startup_source": (
        "hold_music.startup_source is gone: its adapter is hold_music.startup.adapter and its settings "
        "are in [hold_music.startup.<adapter>]"
    ),
    "volume": "hold_music.volume moved to channels.hold_music.gain, the gain of the hold music's channel",
}


class StartupMusicSettings(AdaptedSection):
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="none",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`, of the music played while the speech server is still loading; `none`, "
            "the default, plays nothing after the recorded notice. Its settings sit in the table named after it, "
            "such as `[hold_music.startup.folder]`. Pick a sound unlike the hold music, so that a slow start is "
            "not mistaken for the assistant at work. It plays on the hold music's channel, with the fades of the hold "
            "music, after "
            "the recorded notice that the voice is starting, and stops once the voice is ready. A change needs "
            "a restart."
        ),
    )


class HoldMusicSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    kept: ClassVar[frozenset[str]] = frozenset({"startup"})
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="file",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`, of the music played while you wait for a reply: `file`, looped, `folder`, "
            "whose files play in a shuffled order, each pass through them reshuffled, `stream`, a live stream "
            "such as a radio, `subsonic`, songs drawn at random from a server such as Navidrome, or `none`, no "
            "music at all. Its settings sit in the table named after it, such as `[hold_music.folder]`. The "
            "audio is decoded as it plays, and each hold picks up where the last one stopped, except a live "
            "stream, opened again at each hold; a change of this section starts the music again with a new "
            'pick. By default, the file "A cup of tea" by TAD, CC0, shipped with the `file` adapter, looped.'
        ),
    )
    delay: float = Field(
        default=2.0,
        description=(
            "How long after Claude starts working, or after the end of its voice, the music starts, in seconds."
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
        description="What Claude's `play` tool plays, below the notifications; it waits during a pause by default.",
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


class TransportSettings(AdaptedSection):
    adapter: Annotated[str, Field(min_length=1)] = Field(
        description=(
            "Name of the transport adapter, as its package registers it in the entry point group "
            "`aican.transports`. Its settings sit in the table named after it, such as `[transport.mumble]`. "
            "A change needs a restart."
        ),
    )
    listened: frozenset[str] = Field(
        default=frozenset(),
        description=(
            "Identifiers of the people the bridge listens to, as the transport names them. Empty, the bridge "
            "listens to everyone, and warns at start."
        ),
        json_schema_extra=_without_default,
    )
    distrusted: frozenset[Annotated[str, AfterValidator(_capability)]] = Field(
        default=frozenset(),
        description=(
            "Capabilities the adapter declares and the bridge does not trust, such as `cancels_echo`: "
            "the bridge then does that work itself, as for an adapter that lacks the capability."
        ),
        json_schema_extra=_without_default,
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


REMOVED_CLIP_KEYS: dict[str, str] = {
    "volume": "clips.volume moved to channels.clip.gain, the gain of the clips' channel",
    "directory": (
        'clips.directory became directories in [clips.source.folder], a list: directories = ["/path/to/clips"]'
    ),
    "largest": "clips.largest is gone: a clip is streamed, whatever its size",
    "longest": "clips.longest is gone: a clip is streamed, whatever its length",
}


CLIPS_SOURCE: dict[str, object] = {
    "adapter": "folder",
    "folder": {"directories": [str(user_state_path(APP_NAME) / "clips")]},
}


class ClipsSourceSettings(AdaptedSection):
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default="folder",
        description=(
            "Name of the audio source adapter, as its package registers it in the entry point group "
            "`aican.audio_sources`. Its settings sit in the table named after it, such as `[clips.source.folder]`. "
            "A change needs a restart."
        ),
    )


class ClipsSettings(Section):
    source: ClipsSourceSettings = Field(
        default_factory=lambda: ClipsSourceSettings.model_validate(CLIPS_SOURCE),
        description=(
            "Where Claude's `play` tool reads audio files, through an audio source adapter that finds a "
            "file by its path, `folder` by default: the tool's description tells Claude where a file must "
            "be. With `folder`, a directory may itself be a link to another one; a link inside them to a "
            "file outside every directory is refused."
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


class UnderstandingSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=ENCODER_DEFAULT_ADAPTER, description=_shared(ENCODER_SCHEMA, "adapter")
    )
    threshold: float = Field(
        default=0.6,
        description=(
            "The cosine similarity to its closest example a sentence needs to take a route; the presence "
            "route asks 0.7, and the end and stop routes 0.75, set in each language's pack. 0.6 sits "
            "above the 0.5 to 0.65 that MiniLM gives two unrelated sentences."
        ),
    )


class ToolCallsSettings(AdaptedSection):
    replaced: ClassVar[bool] = True
    adapter: Annotated[str, Field(min_length=1)] = Field(
        default=TOOL_CALL_DEFAULT_ADAPTER, description=_shared(TOOL_CALL_SCHEMA, "adapter")
    )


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
    reference_delay: NonNegativeFloat = Field(
        default=0.5, description=_shared(INPUT_PROCESSOR_SCHEMA, "reference_delay")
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
type BusName = Annotated[str, Field(pattern=r"^[A-Za-z_][\w-]*(\.[A-Za-z_][\w-]*)+$", max_length=255)]
type ObjectPath = Annotated[str, Field(pattern=r"^/([A-Za-z0-9_]+(/[A-Za-z0-9_]+)*)?$", max_length=255)]
type DescriptionLink = Annotated[str, Field(pattern=r"^(https://[^\s]+|/.+|~.*)$")]
type SheetSource = Literal["mcp", "dbus", "cobra", "argcomplete"]
ToolChannel = Literal["programs", "alarm", "notification"]


def _a_desktop_file_id(desktop: str) -> str:
    if desktop.endswith(".desktop"):
        message = f"desktop names the entry without its suffix: {desktop.removesuffix('.desktop')!r}"
        raise ValueError(message)
    return desktop


type DesktopId = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$", max_length=255), AfterValidator(_a_desktop_file_id)
]

DEFAULT_SHEET_SOURCES: tuple[SheetSource, ...] = ("mcp", "dbus", "cobra", "argcomplete")


class McpServerSettings(Section):
    command: str = Field(description="The program of the tool's MCP server, run on stdio.")
    args: tuple[str, ...] = Field(default=(), description="Its arguments.")


class ToolSettings(Section):
    alias: Alias = Field(
        description=(
            "The name you say: letters, digits, underscores, spaces and hyphens, starting with no space "
            "or hyphen, at most 64 characters, naming one tool whatever its case."
        )
    )
    command: str | None = Field(default=None, description="The tool's program, found on the `PATH`.")
    mcp: McpServerSettings | None = Field(
        default=None, description="The tool's MCP server on stdio, as in an MCP client's configuration."
    )
    dbus: BusName | None = Field(
        default=None, description="The tool's well-known name on the session bus, such as `org.mpris.MediaPlayer2.vlc`."
    )
    dbus_path: ObjectPath | None = Field(
        default=None,
        description=(
            "The object the linked descriptions describe, such as `/org/mpris/MediaPlayer2`: a description file "
            "names its interfaces, not the path they live at. Required with `dbus_description`."
        ),
    )
    dbus_description: tuple[DescriptionLink, ...] = Field(
        default=(),
        description=(
            "D-Bus introspection files describing the application, https links or local paths; when given, the "
            "running application is never introspected, and a commit pinned in a link freezes it."
        ),
    )
    desktop: DesktopId | None = Field(
        default=None,
        description=(
            "The id of the application's desktop entry, such as `vlc`, without `.desktop`: its launch joins the "
            "command sheet."
        ),
    )
    launch: tuple[Annotated[str, Field(min_length=1)], ...] = Field(
        default=(),
        description=(
            'The program and arguments that launch the application, such as `["cvlc", "--control", "dbus"]`, '
            "instead of its desktop entry: run without a shell, followed by the paths or addresses given, and told "
            "the output of its channel in `PULSE_SINK`."
        ),
    )
    auto: dict[Annotated[str, Field(min_length=1)], bool] = Field(
        default_factory=dict,
        description=(
            "Whether the bridge runs an accepted command by itself when you say it, `true`, or leaves it to the "
            "assistant as your words, `false`, keyed by its name in the command sheet, such as "
            '`"org.mpris.MediaPlayer2.Quit" = true`; a command left out keeps the default of the standard the '
            "tool follows, and a command that reads a value goes through the assistant even set to `true`."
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

    @model_validator(mode="after")
    def _a_tool_is_reached_some_way(self) -> Self:
        if self.command is None and self.mcp is None and self.dbus is None:
            message = f"tool {self.alias!r} needs a command, an mcp server or a dbus name"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_description_describes_one_object_of_a_name(self) -> Self:
        if self.dbus_description and self.dbus is None:
            message = f"tool {self.alias!r} links a dbus_description without a dbus name"
            raise ValueError(message)
        if self.dbus_description and self.dbus_path is None:
            message = f"tool {self.alias!r} links a dbus_description without its dbus_path"
            raise ValueError(message)
        if self.dbus_path is not None and not self.dbus_description:
            message = f"tool {self.alias!r} gives a dbus_path without a dbus_description"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_desktop_entry_launches_a_d_bus_application(self) -> Self:
        if self.desktop is not None and self.dbus is None:
            message = f"tool {self.alias!r} names a desktop entry without a dbus name"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_launch_command_launches_a_d_bus_application_one_way(self) -> Self:
        if self.launch and self.dbus is None:
            message = f"tool {self.alias!r} declares a launch command without a dbus name"
            raise ValueError(message)
        if self.launch and self.desktop is not None:
            message = f"tool {self.alias!r} is launched either by its desktop entry or by its launch command, not both"
            raise ValueError(message)
        return self


def _each_alias_names_one_tool(tools: tuple[ToolSettings, ...]) -> tuple[ToolSettings, ...]:
    aliases = [tool.alias.casefold() for tool in tools]
    if len(set(aliases)) != len(aliases):
        message = "two tools share an alias"
        raise ValueError(message)
    return tools


type Tools = Annotated[tuple[ToolSettings, ...], AfterValidator(_each_alias_names_one_tool)]


class McpSheetSettings(Section):
    timeout: PositiveFloat = Field(default=10.0, description="Seconds the MCP server has to start and list its tools.")


class DbusSheetSettings(Section):
    timeout: PositiveFloat = Field(
        default=5.0, description="Seconds the application on the bus has to describe itself."
    )
    largest: PositiveInt = Field(default=64, description="The most objects read from its tree.")


class CompletionSheetSettings(Section):
    timeout: PositiveFloat = Field(default=5.0, description="Seconds each completion request may take.")
    depth: Annotated[int, Field(ge=1, le=3)] = Field(
        default=2, description="How many levels of subcommands are asked for."
    )
    largest: PositiveInt = Field(default=500, description="The most commands kept.")


class CommandSheetsSettings(Section):
    directory: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        default=user_data_path(APP_NAME) / "sheets",
        description=(
            "Where one sheet per accepted tool is written, `<alias>.json`, beside "
            "`authorizations.state.json`, the choices of the terminal's authorization."
        ),
        json_schema_extra={"default": "~/.local/share/aican/sheets"},
    )
    sources: tuple[SheetSource, ...] = Field(
        default=DEFAULT_SHEET_SOURCES,
        description=(
            "The sources tried for each tool, in this order, each at most once; the first that lists a "
            "command makes the sheet, and the next ones are not tried."
        ),
    )
    mcp: McpSheetSettings = Field(
        default=McpSheetSettings(),
        description="How a tool's MCP server is asked for its sheet.",
        json_schema_extra=_without_default,
    )
    dbus: DbusSheetSettings = Field(
        default=DbusSheetSettings(),
        description="How a tool's D-Bus introspection is read.",
        json_schema_extra=_without_default,
    )
    cobra: CompletionSheetSettings = Field(
        default=CompletionSheetSettings(),
        description="How a cobra program's completion is asked.",
        json_schema_extra=_without_default,
    )
    argcomplete: CompletionSheetSettings = Field(
        default=CompletionSheetSettings(),
        description="How an argcomplete program's completion is asked.",
        json_schema_extra=_without_default,
    )

    @model_validator(mode="after")
    def _each_source_is_tried_once(self) -> Self:
        if len(set(self.sources)) != len(self.sources):
            message = "command_sheets.sources lists a source twice"
            raise ValueError(message)
        return self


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
    clips: ClipsSettings = Field(
        default=ClipsSettings(),
        description="The audio files Claude's `play` tool plays.",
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
            "what Claude's `play` tool plays; `programs`, the sound of your own programs; `hold_music`, the hold "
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
        description="How your own programs cut the bridge off or have it say a notification.",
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
            "What says the short acknowledgement after your words: `router`, the default, or `claude_code`, "
            "which has a Claude model write it and falls back on the `fallback`."
        ),
        json_schema_extra=_without_default,
    )
    assistant: AssistantSettings = Field(
        default=AssistantSettings(),
        description="The assistant the bridge talks to.",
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
            "What keeps the audio the bridge hears and plays: `none`, the default, or `files`. Never "
            "sent to the telemetry nor to Sentry."
        ),
        json_schema_extra=_without_default,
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
            "`command`, `mcp` or `dbus`."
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


def unit_file(name: str) -> Path:
    return user_config_path("systemd") / "user" / name


def read_config(config_file: Path) -> dict[str, object]:
    return tomllib.loads(config_file.read_text(encoding="utf-8")) if config_file.exists() else {}
