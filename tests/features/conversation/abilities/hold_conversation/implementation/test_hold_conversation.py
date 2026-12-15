from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

import anyio
import pytest
from anyio import wait_all_tasks_blocked
from anyio.abc import ObjectReceiveStream
from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.domain.ports import (
    Acknowledgement,
    AgentFailedNotice,
    Handover,
    Listening,
    NotificationVoice,
    OrderConfirmation,
    RequestedMusic,
    TransportNotice,
    Voice,
    VoiceFailedNotice,
    VoiceLostWarning,
    VoiceStartingNotice,
    Written,
)
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.end_of_turn import Combination, EndOfTurn
from aican.features.conversation.domain.turn_taking import (
    AgentFailed,
    AgentsChanged,
    Asked,
    AssistantBusy,
    AssistantIdle,
    ClipStopAsked,
    CutAsked,
    Event,
    LeaveAsked,
    NotificationAsked,
    OrderDone,
    Ordering,
    PauseAsked,
    Rebuilt,
    Recording,
    ResumeAsked,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    Transcribed,
    TransportKept,
    TransportSwitchAsked,
    TransportSwitched,
    VoiceDetected,
    VoiceFailed,
    VoiceLoading,
    VoiceReady,
)
from aican.features.conversation.domain.turn_trace import (
    Acknowledged,
    Counted,
    FinishedTurn,
    Forwarded,
    Report,
    Span,
    Understood,
)


def plain_words(text: str, *, at: float) -> Transcribed:
    return Transcribed(
        ordered=None, text=text, at=at, noise=False, stops=False, answered=False, approving=False, confirming=False
    )


pytestmark = pytest.mark.anyio

LATER = 100.0
SOUND = b"\x01\x00" * 4800
QUESTION_CLIP = b"\x02\x00" * 480
STATEMENT_CLIP = b"\x03\x00" * 480
MUSIC = b"\x04\x00" * 480
FADE = b"\x05\x00" * 48
ANNOUNCEMENT_CLIP = b"\x06\x00" * 480
INSISTED = b"insisted"
DROPPED = b"dropped"
RECORDED = b"\x07\x00" * 4800
WARNING_CLIP = b"\x08\x00" * 480
SOUND_DURATION = 0.1
HORIZON = 1.0
END_QUESTION = "Shall I end the session?"
REBUILT_SOUND = b"\x09\x00" * 4800
LATEST_SOUND = b"\x0a\x00" * 4800


@dataclass(frozen=True)
class StreamedSpeaker:
    played: MemoryObjectSendStream[bytes]

    def play(self, pcm: bytes) -> None:
        self.played.send_nowait(pcm)

    def stop(self) -> None:
        self.played.send_nowait(b"")

    def play_uninterruptible(self, pcm: bytes) -> None:
        self.played.send_nowait(INSISTED + pcm)

    def drop(self) -> None:
        self.played.send_nowait(DROPPED)

    def set_aside(self, *, aside: bool) -> None:
        self.played.send_nowait(SET_ASIDE if aside else BROUGHT_BACK)


@dataclass
class Waits:
    asked: list[float] = field(default_factory=list[float])

    async def __call__(self, seconds: float, /) -> None:
        self.asked.append(seconds)
        if seconds > HORIZON:
            await anyio.sleep_forever()
        await anyio.lowlevel.checkpoint()


@dataclass(frozen=True)
class Refusals:
    refused: MemoryObjectSendStream[str]

    def __call__(self) -> None:
        self.refused.send_nowait("refused")


MORNING = datetime(2026, 12, 11, 9, 30, tzinfo=UTC)
NEWS = NewsWording(
    cut_while_talking="Cut while talking.",
    cut_while_silent="Cut while silent.",
    notification_said="Said a {kind}.",
    notification_missed="Missed a {kind}.",
    order_ran="Ran {order} at {time}.",
    order_failed="Not run: {reason}.",
    cut_off="Cut off.",
    ending_held="Held.",
)
NOTIFICATION_CLIP = b"\x09\x00" * 480


async def notification_voiced(sentence: str) -> bytes | None:
    return None if sentence.startswith("Silent") else NOTIFICATION_CLIP


def nothing_retired() -> None:
    pass


PROMPTLY = 1.0


@dataclass(slots=True)
class Retired:
    told: anyio.Event = field(default_factory=anyio.Event)

    def __call__(self) -> None:
        self.told.set()

    async def was_told(self) -> bool:
        with anyio.move_on_after(PROMPTLY):
            await self.told.wait()
        return self.told.is_set()


@dataclass(slots=True)
class HeldNotification:
    voicing: anyio.Event = field(default_factory=anyio.Event)
    release: anyio.Event = field(default_factory=anyio.Event)

    async def __call__(self, _sentence: str, /) -> bytes | None:
        self.voicing.set()
        await self.release.wait()
        return NOTIFICATION_CLIP


@dataclass(frozen=True)
class FakeMusic:
    played: MemoryObjectSendStream[bytes]
    sound: bytes = MUSIC
    fading: bytes = FADE

    async def __call__(self) -> None:
        self.played.send_nowait(self.sound)

    def fade(self) -> None:
        self.played.send_nowait(self.fading)


@dataclass(frozen=True)
class Clips:
    question: tuple[str, bytes] | None
    statement: tuple[str, bytes] | None

    async def __call__(self, words: str) -> tuple[str, bytes] | None:
        return self.question if words.endswith("?") else self.statement


READY = Clips(question=("Let me see.", QUESTION_CLIP), statement=("All right.", STATEMENT_CLIP))
NOT_READY = Clips(question=None, statement=None)


async def never_chosen(words: str) -> tuple[str, bytes] | None:
    del words
    await anyio.sleep_forever()
    return None


QUESTION = Understood(route="question", ranking=(("question", 0.8), ("idea", 0.3)), fallback=None)
NOTHING = Understood(route=None, ranking=(("idea", 0.2),), fallback=None)


def understood(words: str) -> Understood:
    return QUESTION if words.endswith("?") else NOTHING


ANNOUNCED_SENTENCES = {2: "Two at work."}


def announced(at_work: int) -> tuple[str, bytes] | None:
    sentence = ANNOUNCED_SENTENCES.get(at_work)
    return None if sentence is None else (sentence, ANNOUNCEMENT_CLIP)


def warned() -> tuple[str, bytes] | None:
    return ("The voice is lost.", WARNING_CLIP)


def no_warning_ready() -> tuple[str, bytes] | None:
    return None


STARTING_CLIP = b"\x0b\x00" * 480
FAILED_CLIP = b"\x0f\x00" * 480
STARTUP_MUSIC = b"\x0c\x00" * 480
STARTUP_FADE = b"\x0d\x00" * 48


def starting_noticed() -> tuple[str, bytes] | None:
    return ("The voice is starting.", STARTING_CLIP)


def failure_noticed() -> tuple[str, bytes] | None:
    return ("The voice could not start.", FAILED_CLIP)


def no_failure_notice() -> tuple[str, bytes] | None:
    return None


CHANGED_CLIP = b"\x10\x00" * 480
KEPT_CLIP = b"\x11\x00" * 480


def change_noticed() -> tuple[str, bytes] | None:
    return ("The new transport is active.", CHANGED_CLIP)


def keeping_noticed() -> tuple[str, bytes] | None:
    return ("The old transport is kept.", KEPT_CLIP)


def no_transport_notice() -> tuple[str, bytes] | None:
    return None


AGENT_FAILED_CLIP = b"\x12\x00" * 480


def agent_failure_noticed() -> tuple[str, bytes] | None:
    return ("The agent could not start.", AGENT_FAILED_CLIP)


def no_agent_failure_notice() -> tuple[str, bytes] | None:
    return None


@dataclass(frozen=True)
class Handovers:
    done: list[str] = field(default_factory=list[str])

    def __call__(self) -> None:
        self.done.append("handed over")


UNHANDED = Handovers()


async def written() -> bool:
    return True


async def unwritten() -> bool:
    return False


def no_starting_notice() -> tuple[str, bytes] | None:
    return None


CONFIRMATION_CLIP = b"\x0e\x00" * 480


def confirmed(order: str | None, channel: str | None, /, *, at_limit: bool) -> tuple[str, bytes] | None:
    return (f"{order} of the {channel} {'at its limit' if at_limit else 'done'}.", CONFIRMATION_CLIP)


def no_confirmation_ready(_order: str | None, _channel: str | None, /, *, at_limit: bool) -> tuple[str, bytes] | None:
    del at_limit
    return None


type Hear = Callable[[bytes], Awaitable[None]]


async def voiced(sentence: str, hear: Hear) -> bool:
    if sentence.startswith("Silent"):
        return False
    await hear(SOUND)
    return True


async def recorded(path: str, hear: Hear) -> bool:
    if path.endswith("missing.wav"):
        return False
    await hear(RECORDED)
    return True


def voiced_with(sound: bytes) -> Voice:
    async def voiced(_sentence: str, hear: Hear) -> bool:
        await hear(sound)
        return True

    return voiced


async def voiced_in_pieces(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    await hear(sentence.encode())
    return True


async def broken_after_a_piece(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    return not sentence.startswith("Broken")


async def hanging_after_a_piece(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    await anyio.Event().wait()
    await hear(sentence.encode())
    return True


@dataclass(frozen=True)
class Switches:
    asked: list[str] = field(default_factory=list[str])
    awaiting: list[bool] = field(default_factory=list[bool])

    def pause(self) -> None:
        self.asked.append("pause")

    def resume(self) -> None:
        self.asked.append("resume")

    def await_yes(self, *, pending: bool) -> None:
        self.awaiting.append(pending)


UNSWITCHED = Switches()


@dataclass(frozen=True)
class FakeRequestedMusic:
    stops: list[float] = field(default_factory=list[float])

    def stop(self) -> bool:
        self.stops.append(anyio.current_time())
        return True


UNREQUESTED = FakeRequestedMusic()


@dataclass(frozen=True)
class Voices:
    voice: Voice = voiced
    warning: VoiceLostWarning = no_warning_ready
    ready: bool = True
    starting: VoiceStartingNotice = starting_noticed
    failing: VoiceFailedNotice = failure_noticed
    written: Written = written
    notification: NotificationVoice = notification_voiced
    confirmation: OrderConfirmation = confirmed
    listening: Listening = UNSWITCHED
    requested_music: RequestedMusic = UNREQUESTED
    transport_changed: TransportNotice = change_noticed
    transport_failed: TransportNotice = keeping_noticed
    agent_failed: AgentFailedNotice = agent_failure_noticed
    handover: Handover = UNHANDED


SPOKEN = Voices()
WARNED = Voices(warning=warned)
LOADING = Voices(ready=False)
LOADING_UNRECORDED = Voices(ready=False, starting=no_starting_notice)
UNCONFIRMED = Voices(confirmation=no_confirmation_ready)


NOT_RUNNING = "Player is not running"
CANCELLED = "cancelled"


PAUSED_THE_MUSIC = OrderDone(order="HassMediaPause", channel="programs", at_limit=False)
LOUDEST = OrderDone(order="speak_louder", channel="voice", at_limit=True)


@dataclass(frozen=True)
class FakeOrders:
    ran: list[str] = field(default_factory=list[str])
    obeyed: anyio.Event = field(default_factory=anyio.Event)

    async def run(self, words: str, /) -> OrderDone | str:
        self.ran.append(words)
        self.obeyed.set()
        if words.startswith("Broken"):
            return NOT_RUNNING
        return LOUDEST if words.startswith("Louder") else PAUSED_THE_MUSIC


@dataclass(frozen=True)
class FakeAssistant:
    prompts: MemoryObjectSendStream[Prompt]
    told: MemoryObjectSendStream[str]
    closed: MemoryObjectSendStream[str]

    async def prompt(self, prompt: Prompt) -> None:
        await self.prompts.send(prompt)

    async def tell(self, text: str) -> None:
        await self.told.send(text)

    async def cancel(self) -> None:
        await self.told.send(CANCELLED)

    async def close(self) -> None:
        await self.closed.send("closed")

    async def end(self) -> None:
        await self.closed.send("ended")


@dataclass(frozen=True)
class Talk:
    say: MemoryObjectSendStream[Event]
    played: ObjectReceiveStream[bytes]
    clips: ObjectReceiveStream[bytes]
    forwarded: ObjectReceiveStream[Prompt]
    left: MemoryObjectReceiveStream[str]
    reports: list[Report]
    told: ObjectReceiveStream[str]
    refused: ObjectReceiveStream[str]
    orders: FakeOrders
    mouth: Mouth
    rebuild: MemoryObjectSendStream[Mouth]
    waits: Waits


@dataclass(frozen=True)
class Waiting:
    unanswered: tuple[str, ...] = ()
    confirm_within: float = 60.0


PATIENT = Waiting()
IMPATIENT = Waiting(confirm_within=0.0)


@asynccontextmanager
async def talking(
    acknowledgement: Acknowledgement = READY,
    *,
    music: bool = True,
    settle: float = 0.0,
    voices: Voices = SPOKEN,
    waiting: Waiting = PATIENT,
) -> AsyncGenerator[Talk]:
    say, events = anyio.create_memory_object_stream[Event](100)
    played_in, played_out = anyio.create_memory_object_stream[bytes](100)
    clips_in, clips_out = anyio.create_memory_object_stream[bytes](100)
    forwarded_in, forwarded_out = anyio.create_memory_object_stream[Prompt](100)
    left_in, left_out = anyio.create_memory_object_stream[str](100)
    told_in, told_out = anyio.create_memory_object_stream[str](100)
    refused_in, refused_out = anyio.create_memory_object_stream[str](100)
    orders = FakeOrders()
    rebuild, rebuilds = anyio.create_memory_object_stream[Mouth](100)
    reports: list[Report] = []
    assistant = FakeAssistant(prompts=forwarded_in, told=told_in, closed=left_in)
    hold_music = FakeMusic(played=played_in)
    waits = Waits()

    mouth = Mouth(
        voice=voices.voice,
        recordings=recorded,
        speaker=StreamedSpeaker(played_in),
        clip_speaker=StreamedSpeaker(clips_in),
        assistant=assistant,
        rate=48000,
        clock=lambda: 0.0,
        now=lambda: MORNING,
        sleep=waits,
        acknowledgement=acknowledgement,
        understood=understood,
        announcement=announced,
        voice_lost=voices.warning,
        end_of_turn=EndOfTurn(rules=(), combine=Combination.FIRST_WINS, settle=settle),
        hold_music=hold_music if music else None,
        hold_music_delay=0.0,
        unanswered=waiting.unanswered,
        work_running=("Stop everything?",),
        unanswered_after=0.0,
        answered_most_words=5,
        end_question=(END_QUESTION,),
        confirm_within=waiting.confirm_within,
        telemetry=reports.append,
        refuse_tools=Refusals(refused_in),
        news=NEWS,
        notification_voice=voices.notification,
        orders=orders,
        order_done=voices.confirmation,
        voice_ready=voices.ready,
        voice_starting=voices.starting,
        voice_failed=voices.failing,
        voice_failed_written=voices.written,
        startup_music=FakeMusic(played=played_in, sound=STARTUP_MUSIC, fading=STARTUP_FADE) if music else None,
        retiring=nothing_retired,
        listening=voices.listening,
        requested_music=voices.requested_music,
        transport_changed=voices.transport_changed,
        transport_failed=voices.transport_failed,
        agent_failed=voices.agent_failed,
        transport_handed_over=voices.handover,
    )
    emit = say.clone()
    async with (
        say,
        emit,
        events,
        played_in,
        played_out,
        clips_in,
        clips_out,
        forwarded_in,
        forwarded_out,
        left_in,
        left_out,
        told_in,
        told_out,
        refused_in,
        refused_out,
        rebuild,
        rebuilds,
        anyio.create_task_group() as tasks,
    ):
        _ = tasks.start_soon(hold_conversation, mouth, events, emit, rebuilds)
        yield Talk(
            say=say,
            played=played_out,
            clips=clips_out,
            forwarded=forwarded_out,
            left=left_out,
            reports=reports,
            told=told_out,
            refused=refused_out,
            orders=orders,
            mouth=mouth,
            rebuild=rebuild,
            waits=waits,
        )
        tasks.cancel_scope.cancel()


async def test_an_asked_sentence_is_played() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_words_identical_to_a_sentence_the_bridge_just_said_reach_the_assistant() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Put the player on pause.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(plain_words("Put the player on pause.", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded.text == "Put the player on pause."


async def test_a_recording_is_played_as_its_file_is_read() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=(Recording(name="Silent sample.wav", path="/clips/Silent sample.wav"),), ending=False)
        )
        played = await talk.clips.receive()
    assert played == RECORDED


SAMPLE = Recording(name="sample.wav", path="/clips/sample.wav")
SET_ASIDE = b"aside"
BROUGHT_BACK = b"back"
NOISE = Transcribed(
    ordered=None, text="", at=0.0, noise=True, stops=False, answered=False, approving=False, confirming=False
)


async def test_a_clip_the_speaker_talks_over_is_set_aside_then_brought_back() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=(SAMPLE,), ending=False))
        first = await talk.clips.receive()
        await talk.say.send(VoiceDetected(at=0.0))
        await talk.say.send(NOISE)
        with anyio.fail_after(1):
            moved = (first, await talk.clips.receive(), await talk.clips.receive())
    assert moved == (RECORDED, SET_ASIDE, BROUGHT_BACK)


async def test_a_clip_the_assistant_stops_is_stopped() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=(SAMPLE,), ending=False))
        _ = await talk.clips.receive()
        await talk.say.send(ClipStopAsked(at=0.0))
        with anyio.fail_after(1):
            stopped = await talk.clips.receive()
    assert stopped == b""


async def test_a_recording_that_can_no_longer_be_read_is_skipped_for_the_next_sentence() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=(Recording(name="missing.wav", path="/clips/missing.wav"), "After."), ending=False)
        )
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_recording_is_played_after_the_sentence_before_it() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=("Listen.", Recording(name="sample.wav", path="/clips/sample.wav")), ending=False)
        )
        played = (await talk.played.receive(), await talk.clips.receive())
    assert played == (SOUND, RECORDED)


async def test_a_sentence_without_voice_is_skipped_for_the_next_one() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.", "Spoken sentence."), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_sentence_without_voice_plays_the_warning_that_the_voice_is_lost() -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.",), ending=False))
        played = await talk.played.receive()
    assert played == WARNING_CLIP


async def test_the_warning_that_the_voice_is_lost_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.",), ending=False))
        _ = await talk.played.receive()
    assert "the voice is lost, warned with 'The voice is lost.'" in caplog.text


async def test_a_lost_voice_without_a_warning_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.", "Spoken sentence."), ending=False))
        _ = await talk.played.receive()
    assert "the voice is lost and no warning is ready to say so" in caplog.text


async def test_a_transcript_is_prompted_to_the_assistant() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="How far along are you?", interrupted=False, notes=())


async def test_words_reach_the_assistant_without_waiting_for_their_acknowledgement() -> None:
    async with talking(never_chosen) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="How far along are you?", interrupted=False, notes=())


async def test_an_acknowledgement_that_cannot_be_made_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        _ = await talk.forwarded.receive()
        await anyio.wait_all_tasks_blocked()
    assert "no acknowledgement for 'How far along are you?'" in caplog.text


async def test_words_the_acknowledgement_answers_cancel_the_assistants_turn_once_it_plays() -> None:
    async with talking() as talk:
        await talk.say.send(
            Transcribed(
                text="Can you hear me?",
                at=LATER,
                noise=False,
                stops=False,
                answered=True,
                approving=False,
                confirming=False,
                ordered=None,
            )
        )
        told = await talk.told.receive()
    assert told == CANCELLED


def order(text: str) -> Transcribed:
    return Transcribed(
        text=text,
        at=LATER,
        noise=False,
        stops=False,
        answered=False,
        approving=False,
        confirming=False,
        ordered=Ordering.NAMED,
    )


async def test_an_order_is_run_by_the_bridge() -> None:
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        await talk.orders.obeyed.wait()
    assert talk.orders.ran == ["Player pause."]


async def test_an_order_run_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        await talk.orders.obeyed.wait()
    assert "ran the order 'Player pause.'" in caplog.text


async def test_an_order_that_ran_is_confirmed_aloud_with_what_it_did() -> None:
    async with talking() as talk:
        await talk.say.send(order("Pause the music."))
        played = await talk.played.receive()
    assert played == CONFIRMATION_CLIP


async def test_an_order_that_met_its_bound_is_confirmed_aloud_as_such(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(order("Louder, please."))
        _ = await talk.played.receive()
    assert "confirmed the order with 'speak_louder of the voice at its limit.'" in caplog.text


async def test_an_order_that_ran_is_confirmed_in_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        _ = await talk.played.receive()
    assert "confirmed the order with 'HassMediaPause of the programs done.'" in caplog.text


async def test_an_order_with_no_confirmation_ready_is_not_confirmed(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(voices=UNCONFIRMED) as talk:
        await talk.say.send(order("Player pause."))
        await anyio.wait_all_tasks_blocked()
    assert "no confirmation of an order is ready" in caplog.text


async def test_an_order_that_failed_reaches_the_assistant_with_what_failed() -> None:
    async with talking() as talk:
        await talk.say.send(order("Broken pause."))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="Broken pause.", interrupted=False, notes=(f"Not run: {NOT_RUNNING}.",))


async def test_an_order_that_ran_is_told_with_the_next_words_as_already_done_by_the_bridge() -> None:
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        _ = await talk.played.receive()
        await talk.say.send(plain_words("Hello.", at=LATER))
        forwarded = await talk.forwarded.receive()
    note = "Ran Player pause. at 2026-12-11T09:30:00+00:00."
    assert forwarded == Prompt(text="Hello.", interrupted=False, notes=(note,))


async def test_an_order_told_to_the_assistant_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        _ = await talk.played.receive()
        await talk.say.send(plain_words("Hello.", at=LATER))
        _ = await talk.forwarded.receive()
    assert "orders the bridge ran told to the assistant: 1" in caplog.text


async def test_words_said_in_pieces_reach_the_assistant_as_one_prompt() -> None:
    async with talking() as talk:
        talk.say.send_nowait(plain_words("I would like...", at=LATER))
        talk.say.send_nowait(plain_words("a ticket.", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="I would like... a ticket.", interrupted=False, notes=())


async def test_words_joined_from_pieces_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        talk.say.send_nowait(plain_words("I would like...", at=LATER))
        talk.say.send_nowait(plain_words("a ticket.", at=LATER))
        _ = await talk.forwarded.receive()
    assert "joined 2 pieces said with pauses" in caplog.text


async def test_an_interruption_stops_the_speaker() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(VoiceDetected(at=0.0))
        played = await talk.played.receive()
    assert played == b""


async def test_a_question_is_acknowledged_with_a_question_clip() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        played = await talk.played.receive()
    assert played == QUESTION_CLIP


async def test_a_statement_is_acknowledged_with_a_statement_clip() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        played = await talk.played.receive()
    assert played == STATEMENT_CLIP


async def test_nothing_is_played_before_the_clips_are_ready() -> None:
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        await talk.say.send(SilenceLasted(ticket=0, at=0.0))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_claude_at_work_plays_the_hold_music_after_its_reply() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        played = [await talk.played.receive(), await talk.played.receive()]
    assert played == [SOUND, MUSIC]


async def test_an_assistant_done_without_hold_music_stops_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(music=False) as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = await talk.played.receive()
        await talk.say.send(AssistantIdle())
        await wait_all_tasks_blocked()
    assert "hold music stopped" not in caplog.text


async def test_an_assistant_done_fades_the_hold_music_out() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = [await talk.played.receive(), await talk.played.receive()]
        await talk.say.send(AssistantIdle())
        played = await talk.played.receive()
    assert played == FADE


async def test_words_claude_code_never_answered_are_told_it_does_not_answer() -> None:
    async with talking(NOT_READY, music=False, waiting=Waiting(unanswered=("Claude Code is not answering.",))) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        await talk.say.send(SilenceLasted(ticket=0, at=0.0))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_second_agent_starting_is_announced() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2, at=0.0))
        played = await talk.played.receive()
    assert played == ANNOUNCEMENT_CLIP


async def test_the_announcement_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2, at=0.0))
        _ = await talk.played.receive()
    assert "announced 'Two at work.'" in caplog.text


async def test_an_announcement_not_ready_is_not_played() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=3, at=0.0))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_an_announcement_not_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=3, at=0.0))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
    assert "no announcement ready for 3 agents at work" in caplog.text


async def test_without_hold_music_claude_at_work_stays_silent() -> None:
    async with talking(music=False) as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = await talk.played.receive()
        await wait_all_tasks_blocked()
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def asked_to_confirm(talk: Talk) -> None:
    await talk.say.send(Asked(sentences=("See you tomorrow.",), ending=True))
    _ = await talk.played.receive()
    _ = await talk.played.receive()
    await wait_all_tasks_blocked()


def yes() -> Transcribed:
    return Transcribed(
        text="Yes.",
        at=0.0,
        noise=False,
        stops=False,
        answered=False,
        approving=True,
        confirming=True,
        ordered=None,
    )


async def test_a_goodbye_asks_the_speaker_whether_to_end_the_session() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces)) as talk:
        await talk.say.send(Asked(sentences=("See you tomorrow.",), ending=True))
        heard = [await talk.played.receive() for _ in range(4)]
    assert heard[-1] == END_QUESTION.encode()


async def test_a_goodbye_alone_never_closes_the_session() -> None:
    async with talking(waiting=IMPATIENT) as talk:
        await asked_to_confirm(talk)
        with pytest.raises(anyio.WouldBlock):
            _ = talk.left.receive_nowait()


async def test_a_yes_after_the_goodbye_ends_the_session() -> None:
    async with talking() as talk:
        await asked_to_confirm(talk)
        await talk.say.send(yes())
        with anyio.fail_after(1):
            left = await talk.left.receive()
    assert left == "ended"


async def test_a_short_yes_is_listened_for_once_the_question_is_asked() -> None:
    switches = Switches()
    async with talking(voices=Voices(listening=switches)) as talk:
        await asked_to_confirm(talk)
    assert switches.awaiting[-1]


async def test_a_short_yes_is_no_longer_listened_for_once_the_speaker_said_yes() -> None:
    switches = Switches()
    async with talking(voices=Voices(listening=switches)) as talk:
        await asked_to_confirm(talk)
        await talk.say.send(yes())
        _ = await talk.left.receive()
    assert not switches.awaiting[-1]


async def test_an_end_the_person_asks_for_closes_the_agent_without_ending_the_session() -> None:
    async with talking() as talk:
        await talk.say.send(LeaveAsked(at=0.0))
        with anyio.fail_after(1):
            left = await talk.left.receive()
    assert left == "closed"


async def test_the_question_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await asked_to_confirm(talk)
    assert "asked whether to end the session: waiting 60 s for the speaker's yes" in caplog.text


async def test_a_confirmed_end_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await asked_to_confirm(talk)
        await talk.say.send(yes())
        _ = await talk.left.receive()
    assert "leaving: the speaker confirmed the end of the session" in caplog.text


async def test_an_end_the_person_asks_for_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(LeaveAsked(at=0.0))
        _ = await talk.left.receive()
    assert "leaving: the person asked to end the session" in caplog.text


async def test_a_declined_end_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await asked_to_confirm(talk)
        await talk.say.send(plain_words("No, one more thing.", at=LATER))
        _ = await talk.forwarded.receive()
    assert "the session goes on: the speaker did not confirm its end" in caplog.text


async def test_an_end_left_unconfirmed_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(waiting=IMPATIENT) as talk:
        await asked_to_confirm(talk)
    assert "the session goes on: no yes came in time to end it" in caplog.text


async def test_an_end_dropped_by_a_reply_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await asked_to_confirm(talk)
        await talk.say.send(Asked(sentences=("One more thing.",), ending=False))
        _ = await talk.played.receive()
    assert "the session goes on: the assistant spoke again before the speaker confirmed its end" in caplog.text


async def test_the_silence_already_kept_since_the_end_of_the_voice_is_not_waited_again() -> None:
    async with talking(settle=60.0) as talk:
        await talk.say.send(SpeechEnded(at=-60.0, turn_probability=None))
        await talk.say.send(plain_words("Hello.", at=LATER))
        with anyio.fail_after(1):
            forwarded = await talk.forwarded.receive()
    assert forwarded.text == "Hello."


async def reported_after(*events: Event) -> list[Report]:
    async with talking() as talk:
        for event in events:
            await talk.say.send(event)
        await wait_all_tasks_blocked()
    return talk.reports


async def test_a_dismissed_sound_is_reported_at_once() -> None:
    assert await reported_after(SoundDismissed()) == [Counted(name="sound dismissed")]


def forwarded_reports(reports: list[Report]) -> list[Report]:
    return [report for report in reports if isinstance(report, Forwarded | Acknowledged)]


def finished_reports(reports: list[Report]) -> list[Report]:
    return [report for report in reports if isinstance(report, FinishedTurn)]


async def test_a_forwarded_utterance_is_reported_with_what_was_understood() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0, turn_probability=None),
        plain_words("Where are we?", at=LATER),
    )
    assert forwarded_reports(reports)[0] == Forwarded(
        text="Where are we?",
        interrupted=False,
        understood=QUESTION,
        voice_end=0.0,
        at=0.0,
    )


async def test_the_acknowledgement_played_is_reported_with_the_words_it_answers() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0, turn_probability=None),
        plain_words("Where are we?", at=LATER),
    )
    assert forwarded_reports(reports)[1:] == [Acknowledged(sentence="Let me see.", words="Where are we?", at=0.0)]


async def test_an_utterance_without_a_clip_ready_is_reported_without_acknowledgement() -> None:
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        _ = await talk.forwarded.receive()
        await anyio.wait_all_tasks_blocked()
    assert forwarded_reports(talk.reports) == [
        Forwarded(text="The repository is clean.", interrupted=False, understood=NOTHING, voice_end=0.0, at=0.0)
    ]


async def test_the_turn_under_way_is_reported_when_the_conversation_ends() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0, turn_probability=None),
        plain_words("Hello.", at=LATER),
        SilenceLasted(ticket=0, at=0.0),
    )
    assert finished_reports(reports) == [
        FinishedTurn(
            start=0.0,
            end=0.0,
            steps=(
                Span(name="end of turn", start=0.0, end=0.0, attributes=()),
                Span(name="transcription", start=0.0, end=0.0, attributes=()),
                Span(name="settle", start=0.0, end=0.0, attributes=()),
            ),
            interrupted=False,
            response=None,
        )
    ]


async def test_each_piece_of_a_voice_is_played_as_it_arrives() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces)) as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = (await talk.played.receive(), await talk.played.receive())
    assert played == (SOUND, b"Hello.")


async def test_the_next_sentence_follows_the_whole_voice_of_the_one_before() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces)) as talk:
        await talk.say.send(Asked(sentences=("One.", "Two."), ending=False))
        played = (
            await talk.played.receive(),
            await talk.played.receive(),
            await talk.played.receive(),
            await talk.played.receive(),
        )
    assert played == (SOUND, b"One.", SOUND, b"Two.")


async def test_a_voice_broken_after_a_piece_moves_on_to_the_next_sentence() -> None:
    async with talking(voices=Voices(voice=broken_after_a_piece)) as talk:
        await talk.say.send(Asked(sentences=("Broken sentence.", "Spoken sentence."), ending=False))
        played = (await talk.played.receive(), await talk.played.receive())
    assert played == (SOUND, SOUND)


async def test_an_interruption_cancels_the_voice_still_arriving(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(voices=Voices(voice=hanging_after_a_piece)) as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(VoiceDetected(at=0.0))
        _ = await talk.played.receive()
    assert "synthesis 0 cancelled" in caplog.text


async def test_the_first_audio_of_a_sentence_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
    assert "first audio in 0.00 s: 'Hello.'" in caplog.text


async def test_the_whole_voice_of_a_sentence_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await anyio.wait_all_tasks_blocked()
    assert "voice in 0.00 s for 0.1 s of speech: 'Hello.'" in caplog.text


async def test_a_cut_stops_what_the_bridge_plays() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(CutAsked(at=0.0))
        stopped = await talk.played.receive()
    assert stopped == DROPPED


async def test_a_cut_refuses_the_assistant_s_tools() -> None:
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        refused = await talk.refused.receive()
    assert refused == "refused"


async def test_a_cut_tells_the_assistant_what_was_cut_in_the_words_of_the_language() -> None:
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        told = await talk.told.receive()
    assert told == "Cut while silent."


async def test_a_cut_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        _ = await talk.told.receive()
    assert "cut off by a local program: tools refused until the next message" in caplog.text


def notification(sentence: str, *, kind: str, expires_after: float) -> NotificationAsked:
    return NotificationAsked(sentence=sentence, kind=kind, expires_after=expires_after, uninterruptible_for=0.0)


async def test_a_notification_asked_while_all_is_silent_is_played() -> None:
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER, uninterruptible_for=0.0)
        )
        played = await talk.played.receive()
    assert played == NOTIFICATION_CLIP


async def test_an_uninterruptible_notification_is_played_to_its_end_as_one() -> None:
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER, uninterruptible_for=3.0)
        )
        played = await talk.played.receive()
    assert played == INSISTED + NOTIFICATION_CLIP


async def test_a_notification_longer_than_it_is_uninterruptible_is_played_in_two_parts() -> None:
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(
                sentence="Your tea is ready.", kind="timer", expires_after=LATER, uninterruptible_for=0.0025
            )
        )
        played = (await talk.played.receive(), await talk.played.receive())
    assert played == (INSISTED + NOTIFICATION_CLIP[:240], NOTIFICATION_CLIP[240:])


async def test_the_assistant_is_told_the_kind_of_a_notification_said() -> None:
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER, uninterruptible_for=0.0)
        )
        told = await talk.told.receive()
    assert told == "Said a timer."


async def test_the_assistant_is_told_of_a_notification_that_could_not_be_voiced() -> None:
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(sentence="Silent tea.", kind="timer", expires_after=LATER, uninterruptible_for=0.0)
        )
        told = await talk.told.receive()
    assert told == "Missed a timer."


async def test_the_assistant_is_told_of_a_notification_that_expired_before_a_pause() -> None:
    async with talking() as talk:
        await talk.say.send(VoiceDetected(at=0.0))
        await talk.say.send(
            NotificationAsked(sentence="Your tea is ready.", kind="task", expires_after=0.0, uninterruptible_for=0.0)
        )
        told = await talk.told.receive()
    assert told == "Missed a task."


async def test_a_notification_that_could_not_be_voiced_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(
            NotificationAsked(sentence="Silent tea.", kind="timer", expires_after=LATER, uninterruptible_for=0.0)
        )
        _ = await talk.told.receive()
    assert "the notification 'Silent tea.' could not be voiced" in caplog.text


async def played_after_rebuilding(*rebuilt: bytes) -> bytes:
    async with talking() as talk:
        for sound in rebuilt:
            await talk.rebuild.send(replace(talk.mouth, voice=voiced_with(sound)))
        await talk.say.send(Rebuilt())
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        return await talk.played.receive()


async def test_a_rebuilt_voice_says_the_next_reply() -> None:
    assert await played_after_rebuilding(REBUILT_SOUND) == REBUILT_SOUND


async def test_the_latest_rebuilt_voice_is_taken() -> None:
    assert await played_after_rebuilding(REBUILT_SOUND, LATEST_SOUND) == LATEST_SOUND


async def test_a_rebuild_with_no_new_voice_keeps_the_running_one() -> None:
    assert await played_after_rebuilding() == SOUND


async def test_taking_a_rebuilt_voice_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await played_after_rebuilding(REBUILT_SOUND)
    assert "the rebuilt voice and clips are taken between turns" in caplog.text


async def retired_after_rebuilding(*, taken: bool) -> bool:
    retired = Retired()
    async with talking() as talk:
        await talk.rebuild.send(replace(talk.mouth, voice=voiced_with(REBUILT_SOUND), retiring=retired))
        if taken:
            await talk.say.send(Rebuilt())
            return await retired.was_told()
        await wait_all_tasks_blocked()
        return retired.told.is_set()


async def test_a_rebuilt_mouth_once_taken_retires_what_it_replaced() -> None:
    assert await retired_after_rebuilding(taken=True)


async def test_a_rebuilt_mouth_not_taken_yet_retires_nothing() -> None:
    assert not await retired_after_rebuilding(taken=False)


async def test_a_rebuilt_mouth_passed_over_for_a_later_one_retires_what_it_replaced() -> None:
    passed_over, latest = Retired(), Retired()
    async with talking() as talk:
        await talk.rebuild.send(replace(talk.mouth, retiring=passed_over))
        await talk.rebuild.send(replace(talk.mouth, retiring=latest))
        await talk.say.send(Rebuilt())
        assert (await passed_over.was_told(), await latest.was_told()) == (True, True)


async def retired_while_the_old_mouth_voices_a_notification(*, voiced: bool) -> bool:
    held, retired = HeldNotification(), Retired()
    async with talking(voices=Voices(notification=held)) as talk:
        await talk.say.send(
            NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER, uninterruptible_for=0.0)
        )
        await held.voicing.wait()
        await talk.rebuild.send(replace(talk.mouth, retiring=retired))
        await talk.say.send(Rebuilt())
        await wait_all_tasks_blocked()
        if voiced:
            held.release.set()
            return await retired.was_told()
        return retired.told.is_set()


async def test_what_a_rebuilt_mouth_replaced_stays_while_the_old_one_voices_a_notification() -> None:
    assert not await retired_while_the_old_mouth_voices_a_notification(voiced=False)


async def test_what_a_rebuilt_mouth_replaced_retires_once_the_old_one_voiced_its_notification() -> None:
    assert await retired_while_the_old_mouth_voices_a_notification(voiced=True)


async def played_after_the_rebuilds_end() -> bytes:
    async with talking() as talk:
        await talk.rebuild.aclose()
        await talk.say.send(Rebuilt())
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        return await talk.played.receive()


async def test_a_rebuild_after_the_rebuilds_ended_keeps_the_running_voice() -> None:
    assert await played_after_the_rebuilds_end() == SOUND


async def test_the_startup_music_plays_after_the_notice_that_the_voice_is_starting() -> None:
    async with talking(voices=LOADING) as talk:
        await talk.say.send(VoiceLoading(said=False))
        played = [await talk.played.receive(), await talk.played.receive()]
    assert played == [STARTING_CLIP, STARTUP_MUSIC]


async def test_the_startup_music_plays_alone_before_any_notice_is_recorded() -> None:
    async with talking(voices=LOADING_UNRECORDED) as talk:
        await talk.say.send(VoiceLoading(said=False))
        played = await talk.played.receive()
    assert played == STARTUP_MUSIC


async def test_the_startup_music_fades_once_the_voice_is_ready() -> None:
    async with talking(voices=LOADING_UNRECORDED) as talk:
        await talk.say.send(VoiceLoading(said=False))
        _ = await talk.played.receive()
        await talk.say.send(VoiceReady(sentences=()))
        played = await talk.played.receive()
    assert played == STARTUP_FADE


async def test_a_voice_that_could_not_start_is_said_with_the_recorded_notice() -> None:
    async with talking(voices=LOADING, music=False) as talk:
        await talk.say.send(VoiceFailed())
        played = await talk.played.receive()
    assert played == FAILED_CLIP


async def warned_without_a_notice(written: Written, caplog: pytest.LogCaptureFixture) -> str:
    voices = Voices(ready=False, failing=no_failure_notice, written=written)
    async with talking(voices=voices, music=False) as talk:
        await talk.say.send(VoiceFailed())
        await anyio.wait_all_tasks_blocked()
    return caplog.text


async def test_a_voice_that_could_not_start_is_written_before_any_notice_is_recorded(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "the voice could not start, written on the transport" in await warned_without_a_notice(written, caplog)


async def test_a_voice_that_could_not_start_and_cannot_be_said_at_all_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "neither a recorded notice nor the transport can say so" in await warned_without_a_notice(unwritten, caplog)


async def test_without_a_startup_music_the_voice_ready_plays_nothing_more() -> None:
    async with talking(voices=LOADING_UNRECORDED, music=False) as talk:
        await talk.say.send(VoiceLoading(said=False))
        await talk.say.send(VoiceReady(sentences=("Ready to start.",)))
        played = await talk.played.receive()
    assert played == SOUND


async def test_words_heard_before_the_voice_is_ready_are_dropped_without_an_acknowledgement() -> None:
    async with talking(voices=LOADING) as talk:
        await talk.say.send(plain_words("Where are we?", at=LATER))
        await talk.say.send(VoiceLoading(said=False))
        played = await talk.played.receive()
    assert played == STARTING_CLIP


async def test_the_listening_is_paused_then_resumed_as_the_speaker_asks() -> None:
    switches = Switches()
    async with talking(voices=Voices(listening=switches)) as talk:
        await talk.say.send(PauseAsked(spoken=False))
        await talk.say.send(ResumeAsked(spoken=False, at=LATER))
        await anyio.wait_all_tasks_blocked()
    assert switches.asked == ["pause", "resume"]


async def test_a_cut_stops_the_music_the_speaker_asked_for() -> None:
    music = FakeRequestedMusic()
    async with talking(voices=Voices(requested_music=music)) as talk:
        await talk.say.send(CutAsked(at=LATER))
        await anyio.wait_all_tasks_blocked()
    assert len(music.stops) == 1


async def test_an_end_held_for_a_confirmation_is_asked_aloud() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces), music=False) as talk:
        await talk.say.send(AgentsChanged(at_work=1, at=0.0))
        await talk.say.send(LeaveAsked(at=0.0))
        played = [await talk.played.receive(), await talk.played.receive()]
    assert played[1] == b"Stop everything?"


async def test_an_end_held_for_a_confirmation_is_told_to_the_assistant() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=1, at=0.0))
        await talk.say.send(LeaveAsked(at=0.0))
        told = await talk.told.receive()
    assert told == NEWS.ending_held


async def test_the_handover_of_the_transport_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(TransportSwitchAsked())
        await anyio.wait_all_tasks_blocked()
    assert "the transport is handed over once the voice under way ends, at 0.00 s" in caplog.text


async def test_the_transport_is_handed_over_once_the_voice_under_way_ends() -> None:
    handovers = Handovers()
    async with talking(voices=Voices(handover=handovers)) as talk:
        await talk.say.send(TransportSwitchAsked())
        await anyio.wait_all_tasks_blocked()
    assert handovers.done == ["handed over"]


async def test_a_new_transport_that_became_active_is_said_with_its_notice() -> None:
    async with talking(music=False) as talk:
        await talk.say.send(TransportSwitchAsked())
        await talk.say.send(TransportSwitched())
        played = await talk.played.receive()
    assert played == CHANGED_CLIP


async def test_a_failed_switch_of_the_transport_is_said_with_its_notice() -> None:
    async with talking(music=False) as talk:
        await talk.say.send(TransportSwitchAsked())
        await talk.say.send(TransportKept())
        played = await talk.played.receive()
    assert played == KEPT_CLIP


async def said_without_a_notice(ended: Event, caplog: pytest.LogCaptureFixture) -> str:
    caplog.set_level("INFO")
    voices = Voices(transport_changed=no_transport_notice, transport_failed=no_transport_notice)
    async with talking(voices=voices, music=False) as talk:
        await talk.say.send(TransportSwitchAsked())
        await talk.say.send(ended)
        await anyio.wait_all_tasks_blocked()
    return caplog.text


async def test_a_new_transport_active_before_its_notice_is_recorded_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "the new transport is active, and no recorded notice says it yet" in await said_without_a_notice(
        TransportSwitched(), caplog
    )


async def test_a_failed_switch_before_its_notice_is_recorded_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    assert "the new transport failed and the old one is kept, and no recorded notice says it yet" in (
        await said_without_a_notice(TransportKept(), caplog)
    )


async def test_an_agent_that_could_not_start_is_said_with_its_notice() -> None:
    async with talking(music=False) as talk:
        await talk.say.send(AgentFailed())
        played = await talk.played.receive()
    assert played == AGENT_FAILED_CLIP


async def logged_without_an_agent_failure_notice(caplog: pytest.LogCaptureFixture) -> str:
    caplog.set_level("INFO")
    async with talking(voices=Voices(agent_failed=no_agent_failure_notice), music=False) as talk:
        await talk.say.send(AgentFailed())
        await anyio.wait_all_tasks_blocked()
    return caplog.text


async def test_an_agent_that_could_not_start_before_its_notice_is_recorded_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "the agent could not start, and no recorded notice says it yet" in (
        await logged_without_an_agent_failure_notice(caplog)
    )
