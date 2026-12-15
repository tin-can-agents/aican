import re
import tomllib
from importlib.resources import files
from typing import TYPE_CHECKING, Annotated, ClassVar, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from aican.configuration.settings import Language


class _Strict(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class AcknowledgementRoute(_Strict):
    name: str
    examples: tuple[str, ...]
    sentences: tuple[str, ...]
    threshold: float | None = None
    stops: bool = False
    ends: bool = False
    greets: bool = False
    answers: bool = False


def _a_pattern(pattern: str) -> str:
    try:
        _ = re.compile(pattern)
    except re.PatternError as error:
        message = f"{pattern!r} is not a regular expression: {error}"
        raise ValueError(message) from error
    return pattern


CHANNELS: Final = frozenset({"programs", "alarm", "notification"})


def _every_channel(channels: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    if channels.keys() != CHANNELS:
        message = f"the channels named are {', '.join(sorted(CHANNELS))}, not {', '.join(sorted(channels))}"
        raise ValueError(message)
    return channels


MIX_CHANNELS: Final = frozenset({"voice", "alarm", "notification", "clip", "programs", "hold_music"})


def _channels_only(on_channel: dict[str, str]) -> dict[str, str]:
    unknown = sorted(on_channel.keys() - MIX_CHANNELS)
    if unknown:
        message = f"{', '.join(unknown)} is not a channel: they are {', '.join(sorted(MIX_CHANNELS))}"
        raise ValueError(message)
    return on_channel


class OrderConfirmation(_Strict):
    sentence: str
    on_channel: Annotated[dict[str, str], AfterValidator(_channels_only)] = {}
    at_limit: str | None = None


class ConfirmationWording(_Strict):
    general: str
    orders: dict[str, OrderConfirmation]


class PhrasingWording(_Strict):
    prompt: str
    warm_up: str
    forbidden: tuple[Annotated[str, AfterValidator(_a_pattern)], ...]


class ListeningWording(_Strict):
    pause: Annotated[frozenset[str], Field(min_length=1)]
    resume: Annotated[frozenset[str], Field(min_length=1)]


def _distinct(wording: ListeningWording) -> ListeningWording:
    both = sorted(wording.pause & wording.resume)
    if both:
        message = f"{', '.join(both)} both pauses and resumes the listening"
        raise ValueError(message)
    return wording


class AgentAnnouncements(_Strict):
    none_at_work: str
    at_work: tuple[str, ...]
    many_at_work: str


class EndingWording(_Strict):
    question: str
    yes: frozenset[str]


class LocalControlWording(_Strict):
    cut_while_talking: str
    cut_while_silent: str
    notification_said: str
    notification_missed: str
    ending_held: str


class LanguagePack(_Strict):
    code: str
    voice: str
    acknowledgements: tuple[AcknowledgementRoute, ...]
    neutral_acknowledgements: tuple[str, ...]
    neutral_question_acknowledgements: tuple[str, ...]
    announcements: AgentAnnouncements
    listening: Annotated[ListeningWording, AfterValidator(_distinct)]
    ending: EndingWording
    local_control: LocalControlWording
    unanswered: str
    voice_lost: str
    work_running: str
    refused_tool: str
    waiting_tool: str
    waiting_tools: str
    new_session: str
    failed_prompt: str
    compacting: str
    still_compacting: str
    compacted: str
    unsaid_reminder: str
    unreported_reminder: str
    voice_back: str
    order_ran: str
    order_failed: str
    cut_off: str
    foreground_refusal: str
    unannounced_refusal: str
    command_action: str
    search_action: str
    web_action: str
    voice_starting: str
    voice_failed: str
    voice_ready: str
    transport_changed: str
    transport_failed: str
    agent_failed: str
    confirmations: ConfirmationWording
    reply_tool_description: str
    reply_text_description: str
    end_tool_description: str
    end_text_description: str
    board_tool_description: str
    play_tool_description: str
    play_path_description: str
    play_label_description: str
    stop_clip_tool_description: str
    listen_tool_description: str
    listen_name_description: str
    control_listening_tool_description: str
    hallucinations: frozenset[str]
    hallucination_prefixes: tuple[str, ...]
    approvals: frozenset[str]
    reply_openings: Annotated[tuple[Annotated[str, Field(min_length=1)], ...], Field(min_length=1)]
    reply_conjunctions: Annotated[tuple[Annotated[str, Field(min_length=1)], ...], Field(min_length=1)]
    orders: dict[str, tuple[str, ...]]
    channels: Annotated[dict[str, tuple[str, ...]], AfterValidator(_every_channel)]
    phrasing: PhrasingWording | None = None
    instructions: str

    @property
    def greetings(self) -> tuple[str, ...]:
        return tuple(sentence for route in self.acknowledgements if route.greets for sentence in route.sentences)


def parse_language_pack(text: str, *, instructions: str) -> LanguagePack:
    return LanguagePack.model_validate({**tomllib.loads(text), "instructions": instructions})


def _packaged(language: Language, extension: str) -> str:
    return files("aican.configuration").joinpath("languages", f"{language}.{extension}").read_text(encoding="utf-8")


def language_pack(language: Language) -> LanguagePack:
    return parse_language_pack(_packaged(language, "toml"), instructions=_packaged(language, "md").strip())
