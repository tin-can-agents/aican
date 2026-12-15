from dataclasses import replace
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING

import anyio
from aican_transport.audio import RATE

from aican.entrypoints.control.direct_orders import RunningOrders
from aican.entrypoints.conversation.listening import ListeningSwitch
from aican.entrypoints.hearing.hearing import end_of_turn_of
from aican.entrypoints.speaking.effects import HOLD_MUSIC, STARTUP_MUSIC
from aican.entrypoints.speaking.speech import voice_of, voice_streamed
from aican.entrypoints.transport import written
from aican.entrypoints.understanding.acknowledgement import Acknowledged
from aican.entrypoints.understanding.routing import FollowingStops, interpreting
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import Mouth
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.domain.text import sentences_of

if TYPE_CHECKING:
    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.entrypoints.pipeline import Kit, Pipeline
    from aican.entrypoints.running import Running


def _news(language: LanguagePack) -> NewsWording:
    wording = language.local_control
    return NewsWording(
        cut_while_talking=wording.cut_while_talking,
        cut_while_silent=wording.cut_while_silent,
        notification_said=wording.notification_said,
        notification_missed=wording.notification_missed,
        order_ran=language.order_ran,
        order_failed=language.order_failed,
        cut_off=language.cut_off,
        ending_held=wording.ending_held,
    )


def mouth_of(base: Mouth, pipeline: Pipeline) -> Mouth:
    before, after, superseded = pipeline.before_the_agent, pipeline.after_the_agent, pipeline.superseded
    retiring = superseded.due()
    engine = superseded.held(after.revoicing.voice)
    spoken = after.announcements.spoken_in(engine.fingerprint)
    return replace(
        base,
        voice=partial(voice_streamed, engine),
        recordings=after.recordings,
        acknowledgement=Acknowledged(switch=before.acknowledging, route_of=before.route_of, voice=engine.fingerprint),
        announcement=spoken,
        voice_lost=spoken.voice_lost,
        order_done=spoken.order_done,
        voice_starting=spoken.voice_starting,
        voice_failed=spoken.voice_failed,
        transport_changed=spoken.transport_changed,
        transport_failed=spoken.transport_failed,
        agent_failed=spoken.agent_failed,
        notification_voice=partial(voice_of, engine),
        retiring=retiring,
    )


def now() -> datetime:
    return datetime.now().astimezone()


def base_mouth(settings: Settings, kit: Kit, running: Running) -> Mouth:
    pipeline, language = kit.pipeline, kit.language
    before, after, audio_out, agent = (
        pipeline.before_the_agent,
        pipeline.after_the_agent,
        pipeline.audio_out,
        pipeline.agent,
    )
    retiring = pipeline.superseded.due()
    engine = pipeline.superseded.held(after.revoicing.voice)
    spoken = after.announcements.spoken_in(engine.fingerprint)
    return Mouth(
        voice=partial(voice_streamed, engine),
        recordings=after.recordings,
        speaker=audio_out.player.output(Kind.VOICE),
        clip_speaker=audio_out.player.output(Kind.CLIP),
        assistant=FollowingStops(
            assistant=agent.assistant,
            understanding=before.understanding,
            flag=agent.tool_refusal,
        ),
        rate=RATE,
        clock=anyio.current_time,
        now=now,
        sleep=anyio.sleep,
        acknowledgement=Acknowledged(switch=before.acknowledging, route_of=before.route_of, voice=engine.fingerprint),
        understood=interpreting(before.understanding),
        announcement=spoken,
        voice_lost=spoken.voice_lost,
        order_done=spoken.order_done,
        end_of_turn=end_of_turn_of(settings.end_of_turn),
        hold_music=audio_out.music.holding(HOLD_MUSIC),
        hold_music_delay=settings.hold_music.delay,
        unanswered=sentences_of(language.unanswered),
        work_running=sentences_of(language.work_running),
        unanswered_after=agent.unanswered_after,
        answered_most_words=settings.understanding.answered_most_words,
        end_question=sentences_of(language.ending.question),
        confirm_within=settings.confirm_end_within,
        telemetry=kit.sides.telemetry,
        refuse_tools=agent.tool_refusal.hoist,
        news=_news(language),
        notification_voice=partial(voice_of, engine),
        orders=RunningOrders(direct=before.orders),
        voice_ready=False,
        voice_starting=spoken.voice_starting,
        voice_failed=spoken.voice_failed,
        voice_failed_written=partial(written, pipeline.transport.transports, language.voice_failed),
        transport_changed=spoken.transport_changed,
        transport_failed=spoken.transport_failed,
        agent_failed=spoken.agent_failed,
        transport_handed_over=pipeline.transport.carrier.handed_over,
        startup_music=audio_out.music.holding(STARTUP_MUSIC),
        retiring=retiring,
        listening=ListeningSwitch(player=audio_out.player, recording=kit.sides.recording, running=running),
        requested_music=audio_out.music.background,
    )
