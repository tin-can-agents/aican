from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import anyio
import pytest
from aican_input_processor.ports import DelayEstimator, Estimate, InputProcessor
from aican_kernel.bus import Bus
from aican_transport.received import Frame, Speaker

from aican.configuration.settings import DelayFollowingSettings, InputProcessingSettings, Settings
from aican.entrypoints.hearing.input_processing import (
    Aligning,
    Estimating,
    Processing,
    aligning_of,
    opened_input_processor,
)
from aican.entrypoints.lifecycle import Draining, switched
from aican.features.hearing.abilities.listen.domain.echo_delay import Estimate as Followed
from aican.features.hearing.abilities.listen.domain.echo_delay import Following, started
from aican.features.hearing.abilities.listen.domain.reference import NOTHING_PLAYED, Alignment
from aican.features.hearing.abilities.listen.implementation.listen import DelayFollower
from aican.features.speaking.abilities.mix.domain.played import Played

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

pytestmark = pytest.mark.anyio

RATE = 48000
TWENTY_MS = b"\x01\x00" * 960
FRAME = Frame(pcm=TWENTY_MS, at=2.5, position=0, speaker=Speaker(id="someone", name="Someone"))
PLAYED = Played(pcm=TWENTY_MS, at=2.0)
SETTINGS = Aligning(settings=InputProcessingSettings(adapter="livekit", jitter=0.02), delay=0.45)
RETUNED = Aligning(
    settings=InputProcessingSettings(adapter="livekit", jitter=0.0, follow=DelayFollowingSettings(every=0.001)),
    delay=0.3,
)

DRAINING = Draining(port="input_processing", after=60.0)


@dataclass(frozen=True)
class Same:
    def __call__(self, _heard: bytes, _played: bytes, /) -> Estimate | None:
        return Estimate(delay=0.9, strength=0.5)


@dataclass(frozen=True)
class Nothing:
    def __call__(self, _heard: bytes, _played: bytes, /) -> Estimate | None:
        return None


@dataclass(frozen=True, kw_only=True)
class Subtracting:
    lead: float = 0.23
    estimator: DelayEstimator | None = field(default_factory=Same)

    def __call__(self, heard: bytes, reference: bytes, /) -> bytes:
        return bytes(a - b for a, b in zip(heard, reference, strict=True))


FIXED = Subtracting(estimator=None)


@asynccontextmanager
async def opening(processor: InputProcessor | None) -> AsyncGenerator[InputProcessor | None]:
    yield processor


@asynccontextmanager
async def processing(processor: InputProcessor | None, settings: Aligning = SETTINGS) -> AsyncGenerator[Processing]:
    async with switched(opening(processor), DRAINING) as switch:
        yield Processing(switch, settings, RATE)


@dataclass
class Received:
    frames: list[Frame] = field(default_factory=list)

    async def __call__(self, frame: Frame) -> None:
        self.frames.append(frame)


@dataclass
class Kept:
    played: list[Played] = field(default_factory=list)

    def __call__(self, played: Played, /) -> None:
        self.played.append(played)


async def heard_through(chosen: Processing) -> list[Frame]:
    received = Received()
    await chosen.heard(received)(FRAME)
    return received.frames


def kept_through(chosen: Processing) -> list[Played]:
    kept = Kept()
    chosen.played(kept)(PLAYED)
    return kept.played


def follower_of(chosen: Processing) -> DelayFollower:
    assert chosen.follower is not None
    return chosen.follower


async def test_a_frame_goes_unprocessed_when_nothing_processes_it() -> None:
    async with processing(None) as chosen:
        assert await heard_through(chosen) == [FRAME]


async def test_what_is_played_is_kept_and_not_laid_when_nothing_processes_what_is_heard() -> None:
    async with processing(None) as chosen:
        assert (kept_through(chosen), chosen.processing.timeline) == ([PLAYED], NOTHING_PLAYED)


async def test_what_is_played_is_still_kept_when_what_is_heard_is_processed() -> None:
    async with processing(FIXED) as chosen:
        assert kept_through(chosen) == [PLAYED]


async def test_a_frame_heard_goes_through_the_processor_with_what_was_played_the_delay_before() -> None:
    async with processing(FIXED, Aligning(settings=InputProcessingSettings(), delay=0.5)) as chosen:
        _ = kept_through(chosen)
        assert [frame.pcm for frame in await heard_through(chosen)] == [bytes(len(TWENTY_MS))]


async def test_a_processed_frame_keeps_its_moment_its_position_and_its_speaker() -> None:
    async with processing(FIXED) as chosen:
        frame = (await heard_through(chosen))[0]
        assert (frame.at, frame.position, frame.speaker) == (FRAME.at, FRAME.position, FRAME.speaker)


async def test_the_reference_is_aligned_by_the_settings_with_the_history_an_estimate_reads() -> None:
    async with processing(Subtracting()) as chosen:
        assert chosen.processing.alignment == Alignment(rate=RATE, delay=0.45, jitter=0.02, history=3.0)


async def test_a_fixed_delay_keeps_no_history_and_nothing_follows_it() -> None:
    async with processing(FIXED) as chosen:
        assert (chosen.processing.alignment.history, chosen.follower) == (0.0, None)


async def test_the_echo_is_followed_from_the_whole_delay_by_the_rules_of_the_settings() -> None:
    async with processing(Subtracting()) as chosen:
        follower = follower_of(chosen)
        assert (follower.state, follower.rules, follower.lead) == (
            started(0.68),
            Following(strength=0.15, agreement=0.05, longest=2.0),
            0.23,
        )


async def test_retuned_shared_keys_apply_in_place_and_keep_the_echo_followed() -> None:
    async with processing(Subtracting()) as chosen:
        follower = follower_of(chosen)
        assert await chosen.reload(SETTINGS.settings, RETUNED, Bus(buffer=1).publish)
        assert follower_of(chosen) is follower
        assert chosen.processing.alignment.delay == pytest.approx(0.45)


async def test_a_new_stream_delay_reaches_the_follower_of_the_processor_switched_in() -> None:
    async with processing(Subtracting()) as chosen:
        await chosen.switch.switch(opening(Subtracting(lead=0.1)))
        chosen.apply(SETTINGS)
        assert chosen.processing.alignment.delay == pytest.approx(0.58)


async def test_a_new_transport_follows_the_echo_again_from_the_delay_of_its_table() -> None:
    async with processing(Subtracting()) as chosen:
        chosen.restart(RETUNED)
        assert follower_of(chosen).state == started(0.53)


async def test_a_new_transport_forgets_what_was_played_on_the_one_before() -> None:
    async with processing(FIXED) as chosen:
        _ = kept_through(chosen)
        chosen.restart(SETTINGS)
        assert chosen.processing.timeline == NOTHING_PLAYED


PATIENCE = 5.0
A_FEW_ESTIMATES = RETUNED.settings.follow.every * 5


ESTIMATES_TO_MOVE = 2


@dataclass
class Asked:
    after: int
    reached: anyio.Event = field(default_factory=anyio.Event)
    calls: int = 0

    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None:
        self.calls += 1
        if self.calls == self.after:
            anyio.from_thread.run_sync(self.reached.set)
        return Same()(heard, played)


async def followed_until(chosen: Processing, asked: Asked) -> None:
    with anyio.fail_after(PATIENCE):
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(chosen.follow)
            await asked.reached.wait()
            tasks.cancel_scope.cancel()


async def test_the_follower_moves_the_reference_while_it_runs() -> None:
    asked = Asked(after=ESTIMATES_TO_MOVE + 1)
    async with processing(Subtracting(estimator=asked), RETUNED) as chosen:
        _ = kept_through(chosen)
        _ = await heard_through(chosen)
        await followed_until(chosen, asked)
        assert chosen.processing.alignment.delay == pytest.approx(0.67)


async def test_following_nothing_estimates_nothing() -> None:
    async with processing(FIXED, RETUNED) as chosen:
        with anyio.move_on_after(A_FEW_ESTIMATES):
            await chosen.follow()
        assert chosen.processing.alignment.delay == 0.3


def test_the_reference_is_delayed_by_the_table_of_the_transport_chosen() -> None:
    settings = Settings.model_validate({"transport": {"adapter": "mumble", "mumble": {"reference_delay": 0.2}}})
    assert aligning_of(settings).delay == pytest.approx(0.2)


def test_an_estimate_of_the_processor_is_handed_to_the_domain() -> None:
    assert Estimating(Same())(b"", b"") == Followed(delay=0.9, strength=0.5)


def test_nothing_estimated_is_nothing() -> None:
    assert Estimating(Nothing())(b"", b"") is None


async def test_a_new_adapter_is_opened_through_its_entry_point_and_switched_in() -> None:
    async with processing(FIXED) as chosen:
        loaded = Aligning(settings=InputProcessingSettings(), delay=0.45)
        assert await chosen.reload(SETTINGS.settings, loaded, Bus(buffer=1).publish)
        assert chosen.switch.current is None


async def test_an_adapter_that_cannot_start_leaves_the_running_one(caplog: pytest.LogCaptureFixture) -> None:
    async with processing(FIXED) as chosen:
        loaded = Aligning(settings=InputProcessingSettings(adapter="no-such-processor"), delay=0.45)
        assert not await chosen.reload(SETTINGS.settings, loaded, Bus(buffer=1).publish)
        assert chosen.switch.current is FIXED
    assert "the input processor is kept" in caplog.text


async def test_the_processor_chosen_by_name_is_opened() -> None:
    async with opened_input_processor(InputProcessingSettings(), Bus(buffer=1).publish) as processor:
        assert processor is None
