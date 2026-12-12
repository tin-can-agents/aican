from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican_acknowledgement.ports import Acknowledgement
    from aican_encoder.ports import Scores
    from aican_kernel.bus import Bus
    from aican_transport.ports import Transport
    from aican_transport.received import Frame
    from anyio.abc import ObjectSendStream, TaskGroup

    from aican.configuration.language import LanguagePack
    from aican.entrypoints.control.local import Local
    from aican.entrypoints.conversation.updates import AssistantSide
    from aican.entrypoints.hearing.input_processing import Processing
    from aican.entrypoints.hearing.listening import HearingPorts
    from aican.entrypoints.lifecycle import Retirements, Switched, Watch
    from aican.entrypoints.running import Running
    from aican.entrypoints.side_channels import Recorded, Reporting
    from aican.entrypoints.speaking.audio_out import AudioOut
    from aican.entrypoints.speaking.voicing import AfterTheAgent
    from aican.entrypoints.transport import Exchange
    from aican.entrypoints.understanding.text_stages import Reply
    from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
    from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import Mouth
    from aican.features.conversation.domain.turn_taking import Event
    from aican.features.hearing.abilities.listen.implementation.listen import Tuning
    from aican.features.speaking.abilities.mix.domain.ports import Reference
    from aican.features.understanding.abilities.understand.implementation.understand import Understanding
    from aican.features.understanding.domain.text_stages import TextStage


@dataclass(frozen=True, slots=True, kw_only=True)
class BeforeTheAgent:
    ports: HearingPorts
    stages: tuple[TextStage[Reply], ...]
    orders: DirectOrders
    understanding: Understanding
    scores: Switched[Scores]
    acknowledging: Switched[Acknowledgement]
    route_of: Callable[[str], str | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    transport: Switched[Transport]
    exchange: Exchange
    audio_in: Processing
    before_the_agent: BeforeTheAgent
    agent: AssistantSide
    after_the_agent: AfterTheAgent
    audio_out: AudioOut
    superseded: Retirements


@dataclass(frozen=True, slots=True, kw_only=True)
class SideChannels:
    bus: Bus
    telemetry: Reporting
    recording: Recorded
    local: Local
    voice_watch: Watch


@dataclass(frozen=True, slots=True, kw_only=True)
class Kit:
    pipeline: Pipeline
    sides: SideChannels
    language: LanguagePack


@dataclass(frozen=True, slots=True, kw_only=True)
class Tunable:
    kit: Kit
    running: Running
    tunings: ObjectSendStream[Tuning]
    events: ObjectSendStream[Event]
    base: Mouth
    rebuilds: ObjectSendStream[Mouth]
    tasks: TaskGroup


def heard_through(
    pipeline: Pipeline, recording: Recorded, frames: Callable[[Frame], Awaitable[None]]
) -> Callable[[Frame], Awaitable[None]]:
    return recording.heard(pipeline.audio_in.heard(frames))


def reference_loop(audio_in: Processing, recording: Recorded) -> Reference:
    return audio_in.played(recording.played)
